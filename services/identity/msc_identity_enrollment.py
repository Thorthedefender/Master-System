"""Consent-scoped enrollment extension of HumanIdentityStore.

No inferred identities, historical name matching, or automatic downstream
projection. Scoped enrollment IDs are not legacy person IDs. A configured
grant is an operator-provisioned attestation, not proof of real-world consent.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from contextlib import closing

SCHEMA = "MSC-IDENTITY-ENROLLMENT-1.0"
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")
STATES = {"candidate", "confirmed", "declined", "withdrawn", "retired", "deleted", "merged"}
SOURCE_KINDS = {"self_enrollment", "authorized_import"}
ACTIONS = {"enroll", "review", "associate", "alias", "correct", "withdraw", "delete", "import", "view"}


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def opaque(value):
    if not isinstance(value,str) or not KEY.fullmatch(value):
        raise ValueError("invalid_opaque_identifier")
    return value


def label(value):
    if not isinstance(value,str) or not 1<=len(value)<=160 or not value.strip() or any(unicodedata.category(ch).startswith("C") for ch in value):
        raise ValueError("invalid_display_label")
    return value


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC",label(value)).casefold().split())


def fields(body,required,optional=()):
    if not isinstance(body,dict) or set(required)-set(body) or set(body)-set(required)-set(optional):
        raise ValueError("invalid_request_fields")


@dataclass(frozen=True)
class Scope:
    project: str
    principal: str
    actions: frozenset
    sources: tuple

    def require(self,action):
        if action not in self.actions:
            raise PermissionError("scope_action_denied")

    def source(self,source_id):
        source_id=opaque(source_id)
        matches=[s for s in self.sources if s["source_id"]==source_id]
        if len(matches)!=1:
            raise PermissionError("source_not_authorized")
        return matches[0]


def authorize(header,project):
    """No trusted caller labels: exact token hash and project grant required."""
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("scope_auth_required")
    supplied=hashlib.sha256(header[7:].encode()).hexdigest()
    try:
        grants=json.loads(os.getenv("MSC_IDENTITY_ENROLLMENT_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>1000:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and isinstance(g.get("token_sha256"),str)
                 and hmac.compare_digest(supplied,g["token_sha256"]) and g.get("project")==project]
        if len(matches)!=1:
            raise PermissionError("scope_auth_required")
        grant=matches[0]
        principal=opaque(grant["principal"])
        actions=grant["actions"]
        sources=grant["sources"]
        if not isinstance(actions,list) or any(x not in ACTIONS for x in actions) or not isinstance(sources,list) or len(sources)>1000:
            raise ValueError()
        clean=[]
        for source in sources:
            fields(source,{"source_id","kind","consent_ref","registration_key"}, {"existing_person_id"})
            item={k:opaque(source[k]) for k in ("source_id","consent_ref","registration_key")}
            if source["kind"] not in SOURCE_KINDS:
                raise ValueError()
            item["kind"]=source["kind"]
            if "existing_person_id" in source:
                item["existing_person_id"]=opaque(source["existing_person_id"])
            clean.append(item)
        if len({s["source_id"] for s in clean})!=len(clean):
            raise ValueError()
        return Scope(project,principal,frozenset(actions),tuple(clean))
    except PermissionError:
        raise
    except (KeyError,TypeError,ValueError):
        raise PermissionError("scope_configuration_invalid") from None


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS identity_enrollment(
            identity_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('person','entity')),
            display_label TEXT, normalized_label TEXT, state TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0, existing_person_id TEXT,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, expires_at TEXT,
            FOREIGN KEY(existing_person_id) REFERENCES people(person_id)
        );
        CREATE INDEX IF NOT EXISTS idx_enrollment_scope ON identity_enrollment(project,principal,state,identity_id);
        CREATE TABLE IF NOT EXISTS identity_enrollment_source(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            registration_key TEXT NOT NULL, identity_id TEXT NOT NULL,
            consent_digest TEXT NOT NULL, source_kind TEXT NOT NULL,
            registration_digest TEXT NOT NULL, granted_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,registration_key),
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_identifier(
            project TEXT NOT NULL, namespace TEXT NOT NULL, identifier_digest TEXT NOT NULL,
            identity_id TEXT NOT NULL, PRIMARY KEY(project,namespace,identifier_digest),
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_event(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, identity_id TEXT NOT NULL,
            event_code TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_request(
            project TEXT NOT NULL, principal TEXT NOT NULL, request_key TEXT NOT NULL,
            fingerprint TEXT NOT NULL, receipt_json TEXT NOT NULL,
            PRIMARY KEY(project,principal,request_key)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_subject(
            association_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            source_id TEXT NOT NULL, reference_digest TEXT NOT NULL,
            identity_id TEXT NOT NULL, role TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            UNIQUE(project,principal,source_id,reference_digest,identity_id,role),
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        COMMIT;
    """)


class Enrollment:
    def __init__(self,store):
        self.store=store

    def _row(self,c,scope,identity_id):
        row=c.execute("SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND identity_id=?",
            (scope.project,scope.principal,opaque(identity_id))).fetchone()
        if not row:
            raise KeyError("identity_not_found")
        return row

    def _current_sources(self,c,scope,identity_id):
        allowed={(x["source_id"],x["registration_key"],digest(x["consent_ref"]),x["kind"]) for x in scope.sources}
        receipts=c.execute("SELECT source_id,registration_key,consent_digest,source_kind FROM identity_enrollment_source WHERE identity_id=?",(identity_id,)).fetchall()
        return bool(receipts) and all(tuple(x) in allowed for x in receipts)

    def _confirmed(self,c,scope,identity_id,*,person=True):
        row=self._row(c,scope,identity_id)
        if row["state"]!="confirmed" or (person and row["kind"]!="person") or not self._current_sources(c,scope,identity_id):
            raise PermissionError("current_confirmed_consent_required")
        return row

    def _event(self,c,identity_id,code,revision,ts):
        c.execute("INSERT INTO identity_enrollment_event(identity_id,event_code,revision,created_at) VALUES(?,?,?,?)",
                  (identity_id,code,revision,ts))

    def _minimal(self,row):
        return {"identity_id":row["identity_id"],"kind":row["kind"],"state":row["state"],"revision":row["revision"]}

    def _request(self,c,scope,key,body):
        key=opaque(key)
        fp=digest(body)
        prior=c.execute("SELECT fingerprint,receipt_json FROM identity_enrollment_request WHERE project=? AND principal=? AND request_key=?",
            (scope.project,scope.principal,key)).fetchone()
        if prior:
            if prior[0]!=fp:
                raise ValueError("request_key_conflict")
            return fp,{**json.loads(prior[1]),"idempotent_replay":True}
        return fp,None

    def _save(self,c,scope,key,fp,result):
        c.execute("INSERT INTO identity_enrollment_request VALUES(?,?,?,?,?)",
            (scope.project,scope.principal,key,fp,json.dumps(result,sort_keys=True)))
        return result

    def _register(self,c,scope,body):
        fields(body,{"source_id","registration_key","kind","display_label"},{"namespace","external_id"})
        source=scope.source(body["source_id"])
        registration=opaque(body["registration_key"])
        if registration!=source["registration_key"]:
            raise PermissionError("registration_not_authorized")
        kind=body["kind"]
        if kind not in {"person","entity"}:
            raise ValueError("invalid_identity_kind")
        original=label(body["display_label"])
        normalized=normalize(original)
        namespace=body.get("namespace")
        external=body.get("external_id")
        if (namespace is None)!=(external is None):
            raise ValueError("external_identifier_pair_required")
        if namespace is not None:
            namespace=opaque(namespace).lower()
            if not namespace.startswith("external-"):
                raise ValueError("reserved_identifier_namespace")
            external=digest(opaque(external))
        fp=digest(body)
        old=c.execute("""SELECT s.registration_digest,s.consent_digest,e.* FROM identity_enrollment_source s
            JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE s.project=? AND s.principal=?
            AND s.source_id=? AND s.registration_key=?""",(scope.project,scope.principal,source["source_id"],registration)).fetchone()
        if old:
            if old["registration_digest"]!=fp or old["consent_digest"]!=digest(source["consent_ref"]):
                raise ValueError("registration_conflict")
            return {**self._minimal(old),"deduplicated":True}
        existing=source.get("existing_person_id")
        if existing:
            if kind!="person" or not c.execute("SELECT 1 FROM people WHERE person_id=? AND status='active'",(existing,)).fetchone():
                raise ValueError("existing_record_not_eligible")
            same=c.execute("""SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND existing_person_id=?
                AND state NOT IN ('merged','deleted','retired','withdrawn','declined')""",(scope.project,scope.principal,existing)).fetchall()
            if len(same)>1:
                raise ValueError("ambiguous_existing_enrollment")
            if same and same[0]["normalized_label"]!=normalized:
                raise ValueError("existing_enrollment_label_conflict")
        else:
            same=[]
        if namespace is not None:
            conflict=c.execute("SELECT identity_id FROM identity_enrollment_identifier WHERE project=? AND namespace=? AND identifier_digest=?",
                (scope.project,namespace,external)).fetchone()
            if conflict and (not same or conflict[0]!=same[0]["identity_id"]):
                raise ValueError("ambiguous_identifier_requires_review")
        ts=stamp()
        ident=same[0]["identity_id"] if same else "enroll-"+uuid.uuid4().hex
        if not same:
            c.execute("INSERT INTO identity_enrollment VALUES(?,?,?,?,?,?,'candidate',0,?,?,?,?)",
                (ident,scope.project,scope.principal,kind,original,normalized,existing,ts,ts,
                 (datetime.now(timezone.utc)+timedelta(days=30)).isoformat(timespec="microseconds")))
            self._event(c,ident,"candidate_registered",0,ts)
        c.execute("INSERT INTO identity_enrollment_source VALUES(?,?,?,?,?,?,?,?,?)",
            (scope.project,scope.principal,source["source_id"],registration,ident,digest(source["consent_ref"]),source["kind"],fp,ts))
        if namespace is not None:
            c.execute("INSERT OR IGNORE INTO identity_enrollment_identifier VALUES(?,?,?,?)",(scope.project,namespace,external,ident))
        if same:
            c.execute("UPDATE identity_enrollment SET revision=revision+1,updated_at=? WHERE identity_id=?",(ts,ident))
            self._event(c,ident,"explicit_source_reconciled",same[0]["revision"]+1,ts)
        return {**self._minimal(self._row(c,scope,ident)),"deduplicated":False}

    def register(self,scope,body):
        scope.require("enroll")
        with closing(self.store.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            return self._register(c,scope,body)

    def review(self,scope,identity_id,action,revision,key):
        scope.require("review")
        if action not in {"confirm","decline"}:
            raise ValueError("invalid_candidate_action")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["review",identity_id,action,revision])
            if prior:
                return prior
            row=self._row(c,scope,identity_id)
            if type(revision) is not int or revision!=row["revision"] or row["state"]!="candidate":
                raise ValueError("candidate_revision_or_state_changed")
            if row["expires_at"]<=stamp() or not self._current_sources(c,scope,identity_id):
                raise PermissionError("current_consent_required")
            state="confirmed" if action=="confirm" else "declined"
            ts=stamp()
            c.execute("UPDATE identity_enrollment SET state=?,revision=revision+1,expires_at=NULL,updated_at=? WHERE identity_id=?",
                (state,ts,identity_id))
            self._event(c,identity_id,state,revision+1,ts)
            return self._save(c,scope,key,fp,self._minimal(self._row(c,scope,identity_id)))

    def inventory(self,scope):
        scope.require("view")
        with closing(self.store.connect()) as c:
            rows=c.execute("SELECT kind,state,COUNT(*) FROM identity_enrollment WHERE project=? AND principal=? GROUP BY kind,state",
                (scope.project,scope.principal)).fetchall()
            return {"schema":SCHEMA,"groups":[{"kind":x[0],"state":x[1],"count":x[2]} for x in rows],
                    "authorized_source_count":len(scope.sources),"legacy_people_not_certified":True,
                    "automatic_projection":False}

    def associate(self,scope,source_id,reference,participants):
        scope.require("associate")
        source=scope.source(source_id)
        reference=digest(opaque(reference))
        if not isinstance(participants,list) or not 1<=len(participants)<=20:
            raise ValueError("invalid_participants")
        items=[]
        for p in participants:
            fields(p,{"identity_id","role"})
            if p["role"] not in {"subject","participant"}:
                raise ValueError("invalid_explicit_role")
            items.append((opaque(p["identity_id"]),p["role"]))
        if len(set(items))!=len(items) or sum(role=="subject" for _,role in items)>1:
            raise ValueError("ambiguous_subject_requires_review")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            for ident,role in items:
                self._confirmed(c,scope,ident)
            previous=c.execute("""SELECT identity_id FROM identity_enrollment_subject WHERE project=? AND principal=? AND source_id=?
                AND reference_digest=? AND role='subject' AND state='active'""",(scope.project,scope.principal,source["source_id"],reference)).fetchone()
            if previous and any(role=="subject" and ident!=previous[0] for ident,role in items):
                raise ValueError("subject_conflict_requires_correction")
            ts=stamp()
            for ident,role in items:
                c.execute("INSERT OR IGNORE INTO identity_enrollment_subject VALUES(?,?,?,?,?,?,?,'active',?,?)",
                    ("assoc-"+uuid.uuid4().hex,scope.project,scope.principal,source["source_id"],reference,ident,role,ts,ts))
            return {"schema":SCHEMA,"participants":len(items),"subject_count":sum(r=="subject" for _,r in items),
                    "automatic_attribution":False,"downstream_projection":False}
