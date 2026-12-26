"""PR37-091 repair: exact-reference native domain metadata adapters.

General reasoning authorization never grants these reads. Each typed request
needs a separate, expiring operator-provisioned credential bound to its exact
input and actor; the native person ACL is checked in addition to that grant.
No source payload, raw identity assertion, training or mutation is exposed.
"""
from contextlib import closing
from datetime import datetime,timezone
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from pathlib import Path
from services.fabric import msc_domain_reasoning as domain
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_plan_approval import expiry,unique,ID,HEX
from services.system.msc_master_ownership import ENTRYPOINTS,STORES,owned_path
from services.system.msc_master_capabilities import REGISTRY

ENV="MSC_MASTER_DOMAIN_READ_GRANTS"
HEADER="X-MSC-Domain-Authorization"
SCHEMA="MSC-NATIVE-DOMAIN-METADATA-1.0"
SECRET=secrets.token_bytes(32)
FIELDS={"grant_id","token_sha256","domain","input_sha256","actor_person_id","expires_at"}
LEARNING_SOURCE_FIELD="source_identity_sha256"
ROLES=frozenset({"self","parent","guardian","caregiver","household_member","medical_contributor","viewer"})
MAX_ACL_ROWS=64

def fingerprint(g):
    return hmac.new(SECRET,canonical(g),hashlib.sha256).hexdigest()

def learning_source_identity(kind,reference):
    """Stable exact native source identity, independent of observation/revision."""
    if (type(kind) is not str or not 1<=len(kind)<=128
        or type(reference) is not str or not 1<=len(reference)<=1024):
        raise ValueError("domain_learning_source_identity_invalid")
    return domain.digest(["MSC-LEARNING-SOURCE-1.0",kind,reference])

def grants(environ=None):
    raw=(os.environ if environ is None else environ).get(ENV,"[]")
    try:
        if type(raw) is not str or len(raw)>65536:
            raise ValueError()
        rows=json.loads(raw,object_pairs_hook=unique)
        if type(rows) is not list or len(rows)>64:
            raise ValueError()
        ids=set();tokens=set()
        for r in rows:
            if type(r) is not dict or set(r) not in (FIELDS,FIELDS|{LEARNING_SOURCE_FIELD}):
                raise ValueError()
            if LEARNING_SOURCE_FIELD in r and (r["domain"]!="learning"
                or type(r[LEARNING_SOURCE_FIELD]) is not str or not HEX.fullmatch(r[LEARNING_SOURCE_FIELD])):
                raise ValueError()
            if (r["domain"] not in domain.DOMAINS
                or type(r["grant_id"]) is not str or not ID.fullmatch(r["grant_id"])
                or type(r["actor_person_id"]) is not str or not domain.REF.fullmatch(r["actor_person_id"])
                or any(type(r[k]) is not str or not HEX.fullmatch(r[k]) for k in ("token_sha256","input_sha256"))
                or r["grant_id"] in ids or r["token_sha256"] in tokens):
                raise ValueError()
            expiry(r["expires_at"]);ids.add(r["grant_id"]);tokens.add(r["token_sha256"])
        return rows
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError):
        raise PermissionError("domain_read_policy_invalid") from None

def authorize(observations,headers,*,environ=None,now=None):
    base=domain.inspect(observations,True)
    if not base["typed"]:
        return None
    current=datetime.now(timezone.utc) if now is None else now
    values=headers.get_all(HEADER,[]) if hasattr(headers,"get_all") else [
        v for k,v in headers.items() if type(k) is str and k.lower()==HEADER.lower()]
    if len(values)!=1 or type(values[0]) is not str or not values[0].startswith("Bearer "):
        raise PermissionError("domain_read_grant_required")
    token=values[0][7:]
    if not 32<=len(token)<=512 or any(not 33<=ord(ch)<=126 for ch in token):
        raise PermissionError("domain_read_grant_required")
    hashed=hashlib.sha256(token.encode("ascii")).hexdigest()
    matches=[g for g in grants(environ) if hmac.compare_digest(g["token_sha256"],hashed)
             and (g["domain"],g["input_sha256"])==(base["domain"],base["input_sha256"]) and current<expiry(g["expires_at"])]
    if len(matches)!=1:
        raise PermissionError("domain_read_grant_denied")
    if base["domain"]=="learning" and LEARNING_SOURCE_FIELD not in matches[0]:
        raise PermissionError("domain_learning_source_grant_required")
    return fingerprint(matches[0])

def resolve(base,pin,*,environ=None,now=None):
    current=datetime.now(timezone.utc) if now is None else now
    if type(pin) is not str or not HEX.fullmatch(pin):
        raise PermissionError("domain_read_grant_required")
    matches=[g for g in grants(environ) if hmac.compare_digest(fingerprint(g),pin)
        and (g["domain"],g["input_sha256"])==(base["domain"],base["input_sha256"]) and current<expiry(g["expires_at"])]
    if len(matches)!=1:
        raise PermissionError("domain_read_grant_denied")
    if base["domain"]=="learning" and LEARNING_SOURCE_FIELD not in matches[0]:
        raise PermissionError("domain_learning_source_grant_required")
    return matches[0]

def connect(root,filename):
    path=owned_path(Path(root),"server_runtime",filename)
    if not path.is_file():
        raise PermissionError("domain_source_unavailable")
    con=sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)
    con.row_factory=sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    con.execute("BEGIN")
    return con

def person_access(con,actor,target):
    # Match the native directed view ACL, additionally require both records
    # active and reject local-dev/anonymous bypasses.
    actor_row=con.execute("SELECT status,updated_at FROM people WHERE person_id=?",(actor,)).fetchone()
    person=con.execute("SELECT status,updated_at FROM people WHERE person_id=?",(target,)).fetchone()
    if actor_row is None or person is None or actor_row["status"]!="active" or person["status"]!="active":
        raise PermissionError("domain_person_view_denied")
    acl=[]
    if actor!=target:
        rows=con.execute("""SELECT relationship_id,role,permissions_json,updated_at FROM relationships
            WHERE source_person_id=? AND target_person_id=? AND status='active'
            ORDER BY relationship_id LIMIT ?""",(actor,target,MAX_ACL_ROWS+1)).fetchall()
        if len(rows)>MAX_ACL_ROWS:
            raise PermissionError("domain_person_acl_capacity")
        allowed=False
        for row in rows:
            permissions=json.loads(row["permissions_json"])
            if type(permissions) is not list or any(type(x) is not str for x in permissions):
                raise PermissionError("domain_person_acl_invalid")
            allowed|="view" in permissions
            acl.append([row["relationship_id"],row["role"],permissions,row["updated_at"]])
        if not allowed:
            raise PermissionError("domain_person_view_denied")
    return domain.digest([actor,target,dict(actor_row),dict(person),acl])

def project(root,entrypoint,kind,data,actor,*,source_identity=None):
    if entrypoint not in ENTRYPOINTS:
        raise PermissionError("domain_source_layer_unavailable")
    if kind=="operational":
        ref=data["component_ref"];desc=REGISTRY.by_id.get(ref)
        if desc is not None:
            available=desc.lifecycle=="active" and ENTRYPOINTS.index(entrypoint)>=desc.minimum_layer
            material={"kind":"capability_contract","registered":True,"wired_at_layer":available,
                "contract_revision":desc.revision,"live_health_verified":False}
            return material,domain.digest([ref,desc.revision,desc.lifecycle,desc.minimum_layer,entrypoint])
        owners=[owner for owner,names in STORES.items() if ref in names]
        if len(owners)!=1 or ENTRYPOINTS.index(owners[0])>ENTRYPOINTS.index(entrypoint):
            raise PermissionError("domain_component_ref_denied")
        present=owned_path(Path(root),owners[0],ref).is_file()
        return {"kind":"native_store_inventory","registered":True,"present":present,"live_health_verified":False},domain.digest([ref,owners[0],present])
    if entrypoint!="server_runtime":
        raise PermissionError("domain_source_layer_unavailable")
    with closing(connect(root,"human-identity.sqlite3")) as ident:
        if kind=="identity":
            target=data["person_ref"];access=person_access(ident,actor,target)
            row=ident.execute("SELECT display_name=? AS label_matches,updated_at FROM people WHERE person_id=?",(data["reported_identity"],target)).fetchone()
            matches=bool(row["label_matches"])
            return {"kind":"native_identity_record","active_record":True,"reported_label_matches_record":matches,
                "identity_confirmed":False},domain.digest([target,row["updated_at"],matches,access])
        if kind=="relational":
            if data["predicate"] not in ROLES:
                raise PermissionError("domain_relationship_predicate_denied")
            a=person_access(ident,actor,data["source_id"]);b=person_access(ident,actor,data["target_id"])
            rows=ident.execute("""SELECT relationship_id,status,updated_at FROM relationships
                WHERE source_person_id=? AND target_person_id=? AND role=? ORDER BY relationship_id LIMIT ?""",
                (data["source_id"],data["target_id"],data["predicate"],MAX_ACL_ROWS+1)).fetchall()
            if len(rows)>MAX_ACL_ROWS:
                raise PermissionError("domain_relationship_capacity")
            active=any(row["status"]=="active" for row in rows)
            return {"kind":"native_relationship_record","active_record_present":active,"relationship_accepted":False},domain.digest([a,b,[dict(row) for row in rows]])
        if kind=="learning":
            # No raw learning value, extractor text, source reference or
            # source bytes. Only a registered owner-bound observation state.
            with closing(connect(root,"learning-fabric.sqlite3")) as learning:
                row=learning.execute("""SELECT o.observation_id,o.review_state,o.updated_at AS observation_updated,
                    s.source_id,s.source_kind,s.source_ref,s.person_id,s.status,s.authorization_scope,s.updated_at AS source_updated
                    FROM observations o JOIN sources s ON s.source_id=o.source_id WHERE o.observation_id=?""",
                    (data["example_ref"],)).fetchone()
                if (row is None or row["person_id"]!=actor or row["status"]!="registered" or row["authorization_scope"]!="owner"
                    or row["review_state"] not in ("pending","approved","rejected","outdated")):
                    raise PermissionError("domain_learning_source_denied")
                # The observation may have been rebound to another provider
                # record after the grant was issued. Check the current join,
                # not caller content or the historical observation receipt.
                if source_identity!=learning_source_identity(row["source_kind"],row["source_ref"]):
                    raise PermissionError("domain_learning_source_grant_mismatch")
                people=learning.execute("SELECT person_id FROM source_people WHERE source_id=? ORDER BY person_id LIMIT ?",(row["source_id"],MAX_ACL_ROWS+1)).fetchall()
                if len(people)>MAX_ACL_ROWS or any(p["person_id"]!=actor for p in people):
                    raise PermissionError("domain_learning_source_denied")
                access=person_access(ident,actor,actor)
                return {"kind":"native_learning_observation","review_state":row["review_state"],"source_registered":True,
                    "reported_outcome_verified":False},domain.digest([dict(row),[p["person_id"] for p in people],access])
    raise PermissionError("domain_source_unavailable")

def read(observations,scoped,root,entrypoint,pin,*,environ=None,now=None):
    base=domain.inspect(observations,scoped)
    if not base["typed"]:
        return base
    g=resolve(base,pin,environ=environ,now=now)
    try:
        projection,revision=project(root,entrypoint,base["domain"],observations[domain.FIELD]["input"],g["actor_person_id"],
            source_identity=g.get(LEARNING_SOURCE_FIELD))
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError) as exc:
        raise PermissionError("domain_native_metadata_unavailable") from exc
    # Recheck current authorization after the native read.
    resolve(base,pin,environ=environ,now=now)
    material={"schema":SCHEMA,"domain":base["domain"],"input_sha256":base["input_sha256"],
        "grant_binding":pin,"source_revision_sha256":revision,"projection":projection,
        "source_metadata_read":True,"source_payload_read":False,"grants_authority":False}
    if base["domain"]=="learning":
        material[LEARNING_SOURCE_FIELD]=g[LEARNING_SOURCE_FIELD]
    return {**base,"domain_authority_verified":True,"native_evidence":{**material,"receipt_sha256":domain.digest(material)}}

def verify_native(base,stored):
    if stored.get("domain_authority_verified") is not True or type(stored.get("native_evidence")) is not dict:
        raise ValueError("domain_native_receipt_invalid")
    e=stored["native_evidence"]
    expected={"schema","domain","input_sha256","grant_binding","source_revision_sha256","projection",
        "source_metadata_read","source_payload_read","grants_authority","receipt_sha256"}
    # Historical pre-source-binding receipts remain structurally auditable.
    # A current read requires the new exact grant and will not reproduce them.
    if LEARNING_SOURCE_FIELD in e:
        if (base["domain"]!="learning" or type(e[LEARNING_SOURCE_FIELD]) is not str
            or not HEX.fullmatch(e[LEARNING_SOURCE_FIELD])):
            raise ValueError("domain_learning_source_identity_invalid")
        expected.add(LEARNING_SOURCE_FIELD)
    if (set(e)!=expected or e["schema"]!=SCHEMA or (e["domain"],e["input_sha256"])!=(base["domain"],base["input_sha256"])
        or any(type(e[k]) is not str or not HEX.fullmatch(e[k]) for k in ("grant_binding","source_revision_sha256","receipt_sha256"))
        or e["receipt_sha256"]!=domain.digest({k:v for k,v in e.items() if k!="receipt_sha256"})
        or e["source_metadata_read"] is not True or e["source_payload_read"] is not False or e["grants_authority"] is not False
        or {k:v for k,v in stored.items() if k not in ("domain_authority_verified","native_evidence")}!={k:v for k,v in base.items() if k!="domain_authority_verified"}):
        raise ValueError("domain_native_receipt_invalid")
    p=e["projection"]
    schemas={"capability_contract":("operational",{"registered","wired_at_layer","contract_revision","live_health_verified"}),
        "native_store_inventory":("operational",{"registered","present","live_health_verified"}),
        "native_identity_record":("identity",{"active_record","reported_label_matches_record","identity_confirmed"}),
        "native_relationship_record":("relational",{"active_record_present","relationship_accepted"}),
        "native_learning_observation":("learning",{"review_state","source_registered","reported_outcome_verified"})}
    if type(p) is not dict or type(p.get("kind")) is not str or p["kind"] not in schemas:
        raise ValueError("domain_native_projection_invalid")
    kind,keys=schemas[p["kind"]]
    if kind!=base["domain"] or set(p)!=(keys|{"kind"}):
        raise ValueError("domain_native_projection_invalid")
    for key in keys:
        if key=="review_state":
            if p[key] not in ("pending","approved","rejected","outdated"):
                raise ValueError("domain_native_projection_invalid")
        elif key=="contract_revision":
            if type(p[key]) is not int or p[key]<1:
                raise ValueError("domain_native_projection_invalid")
        elif type(p[key]) is not bool:
            raise ValueError("domain_native_projection_invalid")
        elif key in ("live_health_verified","identity_confirmed","relationship_accepted","reported_outcome_verified") and p[key] is not False:
            raise ValueError("domain_native_projection_invalid")
    return stored
