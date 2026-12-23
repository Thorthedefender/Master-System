"""PR37-154 native review-run evidence anchoring; never admission or dispatch.

The run's internal digest ledger is not an independent scope authority.
Native storage must reconstruct its immutable registered cycle/revision and
corroborate historical mode/review receipts. Historical reads/closure do not
require a still-live grant and never confer a fresh one.
"""
import json
import sqlite3
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_goal_normalization import digest
from services.fabric import msc_plan_revision as revision
from services.fabric import msc_plan_approval as approval
from services.fabric import msc_autonomy_modes as modes
from services.fabric import msc_autonomy_allowlist as allowlist

MAX_CORE=4*1024*1024
MAX_RECEIPT=65536
MAX_REVIEW_ROWS=256
REVISION_MATERIAL=frozenset(revision.MATERIAL.values())|{"alternatives_sha256","expected_effects_sha256","objective_sha256"}

def revision_material(pin):
    return {k:pin.get(k) for k in sorted(REVISION_MATERIAL)}

def reject_constant(_):
    raise ValueError("autonomy_run_nonfinite_json")

def exact_json(raw,limit):
    if type(raw) is not str or len(raw)>limit:
        raise ValueError("autonomy_run_evidence_budget")
    try:
        value=json.loads(raw,object_pairs_hook=approval.unique,parse_constant=reject_constant)
        if type(value) is not dict:
            raise ValueError()
        return value
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise ValueError("autonomy_run_evidence_shape_invalid") from None

def _check(condition,code):
    if not condition:
        raise ValueError(code)

def _historical_mode(con,material,opened,deadline,*,new_work):
    # Validate the complete native mode history first. A later mode change
    # or expired current grant must not rewrite historical state.
    oversize=con.execute("""SELECT 1 FROM cognitive_autonomy_modes
        WHERE typeof(receipt_json)!='text' OR length(CAST(receipt_json AS BLOB))>? LIMIT 1""",(16384*2,)).fetchone()
    _check(oversize is None,"autonomy_run_native_mode_budget")
    latest=modes.stored(con)
    rev=material["mode_revision"]
    _check(1<=rev<=latest["revision"],"autonomy_run_native_mode_missing")
    if new_work:
        _check(rev==latest["revision"],"autonomy_run_native_mode_superseded")
    elif rev<latest["revision"]:
        successor=con.execute("SELECT receipt_json FROM cognitive_autonomy_modes WHERE revision=?",(rev+1,)).fetchone()
        _check(successor is not None and approval.expiry(exact_json(successor[0],MAX_RECEIPT)["changed_at"])>=opened,
               "autonomy_run_native_mode_superseded")
        # Same-clock later transitions can legitimately follow the run.
        # Historical receipts have no shared sequence across these tables.
    row=con.execute("SELECT receipt_json FROM cognitive_autonomy_modes WHERE revision=?",(rev,)).fetchone()
    _check(row is not None,"autonomy_run_native_mode_missing")
    receipt=exact_json(row[0],MAX_RECEIPT)
    _check((receipt["revision"],receipt["mode"],receipt["mode_sha256"])==
           (rev,material["mode"],material["mode_sha256"])
           and approval.expiry(receipt["changed_at"])<=opened
           <approval.expiry(receipt["expires_at"])
           and deadline<=approval.expiry(receipt["expires_at"]),
           "autonomy_run_native_mode_mismatch")

REVIEW_FIELDS=set(approval.BIND)|{"schema","grant_id","reviewer","expires_at","grant_fingerprint",
    "operator_review_attested","execution_approval","execution_allowed","grants_authority",
    "requires_current_grant_recheck","plan_feasibility_verified","receipt_sha256"}

REVOCATION_FIELDS={"schema","grant_id","cycle_id","revision_sha256","original_receipt_sha256",
    "revoked_at","review_grant_active","execution_allowed","grants_authority","revoke_sha256"}

def _historical_revocation(con,receipt,created,opened,*,new_work):
    row=con.execute("""SELECT cycle_id,revision_sha256,revoked_at,
        CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=?
             THEN receipt_json ELSE NULL END FROM cognitive_plan_review_revocations
        WHERE grant_id=?""",(MAX_RECEIPT,receipt["grant_id"])).fetchone()
    if row is None:
        return
    revoked=exact_json(row[3],MAX_RECEIPT)
    _check(set(revoked)==REVOCATION_FIELDS and revoked["schema"]=="MSC-PLAN-REVIEW-REVOCATION-1.0"
           and revoked["revoke_sha256"]==digest({k:v for k,v in revoked.items() if k!="revoke_sha256"})
           and all(revoked[k]==receipt[k] for k in ("grant_id","cycle_id","revision_sha256"))
           and tuple(row[:3])==(revoked["cycle_id"],revoked["revision_sha256"],revoked["revoked_at"])
           and revoked["original_receipt_sha256"]==receipt["receipt_sha256"]
           and revoked["review_grant_active"] is False and revoked["execution_allowed"] is False
           and revoked["grants_authority"] is False
           and approval.expiry(created)<=approval.expiry(revoked["revoked_at"]),
           "autonomy_run_native_revocation_invalid")
    _check(not new_work and approval.expiry(revoked["revoked_at"])>=opened,
           "autonomy_run_native_review_revoked")

def _historical_review(con,material,opened,deadline,*,new_work):
    rows=con.execute("""SELECT grant_id,cycle_id,revision_sha256,
        CASE WHEN typeof(receipt_json)='text' AND length(CAST(receipt_json AS BLOB))<=?
             THEN receipt_json ELSE NULL END,created_at
        FROM cognitive_plan_review_approvals WHERE cycle_id=? AND revision_sha256=?
        ORDER BY grant_id LIMIT ?""",(MAX_RECEIPT,material["cycle_id"],material["revision_sha256"],
        MAX_REVIEW_ROWS+1)).fetchall()
    _check(len(rows)<=MAX_REVIEW_ROWS,"autonomy_run_native_review_budget")
    matches=[]
    for gid,cid,rev,raw,created in rows:
        receipt=exact_json(raw,MAX_RECEIPT)
        _check(set(receipt)==REVIEW_FIELDS and receipt["schema"]==approval.SCHEMA and
               receipt["receipt_sha256"]==digest({k:v for k,v in receipt.items() if k!="receipt_sha256"})
               and (receipt["grant_id"],receipt["cycle_id"],receipt["revision_sha256"])==(gid,cid,rev),
               "autonomy_run_native_review_record_invalid")
        if receipt["receipt_sha256"]!=material["review_receipt_sha256"]:
            continue
        _check(all(receipt[k]==material[k] for k in ("cycle_id","project","scope_sha256","revision_sha256"))
               and receipt["action"]==approval.ACTION
               and receipt["operator_review_attested"] is True
               and receipt["execution_approval"] is False and receipt["execution_allowed"] is False
               and receipt["grants_authority"] is False and receipt["requires_current_grant_recheck"] is True
               and receipt["plan_feasibility_verified"] is False
               and all(type(receipt[k]) is str and approval.ID.fullmatch(receipt[k]) for k in ("grant_id","reviewer"))
               and type(receipt["grant_fingerprint"]) is str and approval.HEX.fullmatch(receipt["grant_fingerprint"])
               and approval.expiry(created)<=opened<approval.expiry(receipt["expires_at"])
               and deadline<=approval.expiry(receipt["expires_at"]),
               "autonomy_run_native_review_mismatch")
        _historical_revocation(con,receipt,created,opened,new_work=new_work)
        matches.append(receipt)
    _check(len(matches)==1,"autonomy_run_native_review_missing")

def validate(con,material,base,*,new_work=False):
    """Sanitize malformed native evidence failures as fail-closed read errors."""
    try:
        _validate(con,material,base,new_work=new_work)
    except (TypeError,KeyError,IndexError,AttributeError,OverflowError,RecursionError,sqlite3.Error):
        raise ValueError("autonomy_run_native_evidence_invalid") from None

def _validate(con,material,base,*,new_work):
    """Revalidate the native binding. The one-column isolated unit fixture
    has no native core and remains strictly review-only; it is not a
    compatibility fallback for an incomplete real core schema.
    """
    columns={r[1] for r in con.execute("PRAGMA table_info(cognitive_cycles)")}
    if columns=={"cycle_id"}:
        # Synthetic isolated accounting fixtures have no native result or
        # revision/approval/mode ledger. Do not silently use fixture mode
        # if native evidence tables exist.
        tables=con.execute("""SELECT name FROM sqlite_master WHERE type='table' AND
            name IN ('cognitive_plan_revision_ledger','cognitive_plan_review_approvals',
                      'cognitive_autonomy_modes') LIMIT 1""").fetchone()
        _check(tables is None,"autonomy_run_native_core_missing")
        return
    _check("result_json" in columns,"autonomy_run_native_core_missing")
    _check(con.in_transaction,"autonomy_run_native_read_transaction_required")
    row=con.execute("""SELECT CASE WHEN typeof(result_json)='text'
        AND length(CAST(result_json AS BLOB))<=? THEN result_json ELSE NULL END
        FROM cognitive_cycles WHERE cycle_id=?""",(2*MAX_CORE,material["cycle_id"])).fetchone()
    _check(row is not None,"autonomy_run_native_cycle_missing")
    cycle=exact_json(row[0],2*MAX_CORE)
    _check(len(canonical(cycle))<=MAX_CORE and cycle.get("cycle_id")==material["cycle_id"],
           "autonomy_run_native_cycle_invalid")
    ledger=con.execute("""SELECT CASE WHEN typeof(receipt_json)='text'
        AND length(CAST(receipt_json AS BLOB))<=? THEN receipt_json ELSE NULL END
        FROM cognitive_plan_revision_ledger WHERE cycle_id=?""",(MAX_RECEIPT,material["cycle_id"])).fetchone()
    _check(ledger is not None,"autonomy_run_native_revision_missing")
    exact_json(ledger[0],MAX_RECEIPT)  # reject duplicate/nonfinite ledger fields
    pin=revision.verify_registered(con,cycle)
    context=cycle["runtime_context"]
    expected={"cycle_id":cycle["cycle_id"],"objective_sha256":digest(cycle["goal"]),
        "project":context["project"],"scope_sha256":pin["scope_sha256"],
        "revision_sha256":pin["revision_sha256"],"graph_sha256":cycle["evidence"]["plan_graph"]["graph_sha256"],
        "source_dependencies_sha256":digest(cycle["evidence"]["source_dependencies"]),
        "policy_revision":context["policy_revision"],"allowlist_sha256":digest(dict(allowlist.ACTIONS))}
    _check(pin["declared"] is True and pin["scope_admitted"] is True
           and all(material[k]==v for k,v in expected.items()),
           "autonomy_run_native_scope_mismatch")
    if "active_revision_material" in material:
        _check(material["active_revision_material"]==revision_material(pin),
               "autonomy_run_native_revision_material_mismatch")
    opened=approval.expiry(base["opened_at"]);deadline=approval.expiry(base["expires_at"])
    _check(deadline<=approval.expiry(cycle["evidence"]["decision_validity"]["expires_at"]),
           "autonomy_run_native_validity_mismatch")
    _historical_mode(con,material,opened,deadline,new_work=new_work)
    _historical_review(con,material,opened,deadline,new_work=new_work)
