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
ACTIONS = {"enroll", "review", "associate", "alias", "correct", "withdraw", "delete", "import", "view", "view_label", "expire", "validate_reference"}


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
    privacy_subjects: frozenset = frozenset()
    not_before: datetime | None = None
    expires_at: datetime | None = None

    def require(self,action):
        _check_grant_window(self.not_before,self.expires_at)
        if action not in self.actions:
            raise PermissionError("scope_action_denied")

    def source(self,source_id):
        source_id=opaque(source_id)
        matches=[s for s in self.sources if s["source_id"]==source_id]
        if len(matches)!=1:
            raise PermissionError("source_not_authorized")
        return matches[0]


def _grant_time(value):
    if type(value) is not str or len(value)>80:
        raise ValueError("invalid_grant_time")
    instant=datetime.fromisoformat(value)
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("invalid_grant_time")
    return instant.astimezone(timezone.utc)


def _check_grant_window(not_before,expires_at):
    now=datetime.now(timezone.utc)
    if not_before is not None and expires_at is not None and not_before>=expires_at:
        raise PermissionError("scope_auth_required")
    if (not_before is not None and now<not_before) or (expires_at is not None and now>=expires_at):
        raise PermissionError("scope_auth_required")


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
        if "revoked" in grant and type(grant["revoked"]) is not bool:
            raise ValueError()
        if grant.get("revoked",False):
            raise PermissionError("scope_auth_required")
        not_before=_grant_time(grant["not_before"]) if "not_before" in grant else None
        expires_at=_grant_time(grant["expires_at"]) if "expires_at" in grant else None
        _check_grant_window(not_before,expires_at)
        principal=opaque(grant["principal"])
        actions=grant["actions"]
        sources=grant["sources"]
        if not isinstance(actions,list) or any(x not in ACTIONS for x in actions) or not isinstance(sources,list) or len(sources)>1000:
            raise ValueError()
        clean=[]
        for source in sources:
            fields(source,{"source_id","kind","consent_ref","registration_key","identity_kind","subject_key"}, {"existing_person_id","reference_ids","participant_subject_keys","aliases","namespace","external_id"})
            item={k:opaque(source[k]) for k in ("source_id","consent_ref","registration_key")}
            if source["kind"] not in SOURCE_KINDS:
                raise ValueError()
            item["kind"]=source["kind"]
            if source["identity_kind"] not in {"person","entity"}:
                raise ValueError()
            item["identity_kind"]=source["identity_kind"]
            item["subject_key"]=opaque(source["subject_key"])
            for name in ("reference_ids","participant_subject_keys","aliases"):
                values=source.get(name,[])
                if not isinstance(values,list) or len(values)>100:
                    raise ValueError()
                item[name]=tuple(label(x) if name=="aliases" else opaque(x) for x in values)
            if "existing_person_id" in source:
                item["existing_person_id"]=opaque(source["existing_person_id"])
            if ("namespace" in source)!=("external_id" in source):
                raise ValueError()
            if "namespace" in source:
                item["namespace"]=opaque(source["namespace"]).lower()
                item["external_id"]=opaque(source["external_id"])
                if not item["namespace"].startswith("external-"):
                    raise ValueError()
            clean.append(item)
        if len({s["source_id"] for s in clean})!=len(clean):
            raise ValueError()
        privacy=grant.get("privacy_subject_keys",[])
        if not isinstance(privacy,list) or len(privacy)>100:
            raise ValueError()
        return Scope(project,principal,frozenset(actions),tuple(clean),frozenset(opaque(x) for x in privacy),not_before,expires_at)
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
            subject_key TEXT NOT NULL,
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
        CREATE TABLE IF NOT EXISTS identity_enrollment_subject_hold(
            project TEXT NOT NULL, principal TEXT NOT NULL, subject_key TEXT NOT NULL,
            state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,subject_key)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_alias(
            alias_id TEXT PRIMARY KEY, identity_id TEXT NOT NULL, project TEXT NOT NULL,
            alias_label TEXT, normalized_alias TEXT, state TEXT NOT NULL,
            source_id TEXT NOT NULL, consent_digest TEXT NOT NULL, created_at TEXT NOT NULL,
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE INDEX IF NOT EXISTS idx_enrollment_alias_conflict ON identity_enrollment_alias(project,normalized_alias,state);
        CREATE TABLE IF NOT EXISTS identity_enrollment_correction(
            correction_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            source_identity_id TEXT NOT NULL, target_identity_id TEXT NOT NULL,
            source_revision INTEGER NOT NULL, target_revision INTEGER NOT NULL,
            state TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            FOREIGN KEY(source_identity_id) REFERENCES identity_enrollment(identity_id),
            FOREIGN KEY(target_identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_correction_member(
            correction_id TEXT NOT NULL, original_association_id TEXT NOT NULL,
            replacement_association_id TEXT NOT NULL,
            PRIMARY KEY(correction_id,original_association_id),
            FOREIGN KEY(correction_id) REFERENCES identity_enrollment_correction(correction_id),
            FOREIGN KEY(original_association_id) REFERENCES identity_enrollment_subject(association_id),
            FOREIGN KEY(replacement_association_id) REFERENCES identity_enrollment_subject(association_id)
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
        CREATE TABLE IF NOT EXISTS identity_enrollment_import_checkpoint(
            project TEXT NOT NULL, principal TEXT NOT NULL, batch_key TEXT NOT NULL,
            bundle_digest TEXT NOT NULL, grant_digest TEXT NOT NULL,
            total INTEGER NOT NULL, next_index INTEGER NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,batch_key)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_import_member(
            project TEXT NOT NULL, principal TEXT NOT NULL, batch_key TEXT NOT NULL,
            member_index INTEGER NOT NULL, identity_id TEXT NOT NULL,
            deduplicated INTEGER NOT NULL,
            PRIMARY KEY(project,principal,batch_key,member_index),
            FOREIGN KEY(project,principal,batch_key) REFERENCES identity_enrollment_import_checkpoint(project,principal,batch_key),
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        CREATE TABLE IF NOT EXISTS identity_enrollment_subject(
            association_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            source_id TEXT NOT NULL, reference_digest TEXT NOT NULL,
            identity_id TEXT NOT NULL, role TEXT NOT NULL, state TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL, source_consent_digest TEXT,
            UNIQUE(project,principal,source_id,reference_digest,identity_id,role),
            FOREIGN KEY(identity_id) REFERENCES identity_enrollment(identity_id)
        );
        COMMIT;
    """)
    # An intermediate draft database may predate subject binding. Never
    # infer the missing subject; such rows remain unverified.
    columns={x[1] for x in conn.execute("PRAGMA table_info(identity_enrollment)")}
    if "subject_key" not in columns:
        conn.execute("ALTER TABLE identity_enrollment ADD COLUMN subject_key TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_subject_scope ON identity_enrollment(project,principal,subject_key,identity_id)")
    columns={x[1] for x in conn.execute("PRAGMA table_info(identity_enrollment_subject)")}
    if "source_consent_digest" not in columns:
        conn.execute("ALTER TABLE identity_enrollment_subject ADD COLUMN source_consent_digest TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_event_revision ON identity_enrollment_event(identity_id,revision,seq)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_source_identity ON identity_enrollment_source(identity_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_subject_identity ON identity_enrollment_subject(identity_id,state)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_page ON identity_enrollment(project,principal,identity_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_enrollment_expiry ON identity_enrollment(project,principal,state,expires_at)")


def grant_fingerprint(scope):
    value={"project":scope.project,"principal":scope.principal,
        "actions":sorted(scope.actions),"sources":sorted(scope.sources,key=lambda x:x["source_id"]),
        "privacy_subjects":sorted(scope.privacy_subjects)}
    # Keep receipts for legacy unbounded declarations compatible, but bind
    # newly declared windows to their exact normalized reviewed bounds.
    if scope.not_before is not None:
        value["not_before"]=scope.not_before.isoformat()
    if scope.expires_at is not None:
        value["expires_at"]=scope.expires_at.isoformat()
    return digest(value)


class Enrollment:
    def __init__(self,store):
        self.store=store

    def _row(self,c,scope,identity_id):
        row=c.execute("SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND identity_id=?",
            (scope.project,scope.principal,opaque(identity_id))).fetchone()
        if not row or row["subject_key"] not in ({x["subject_key"] for x in scope.sources}|scope.privacy_subjects):
            raise KeyError("identity_not_found")
        return row

    def _current_sources(self,c,scope,identity_id):
        row=self._row(c,scope,identity_id)
        allowed={(x["source_id"],x["registration_key"],digest(x["consent_ref"]),x["kind"]) for x in scope.sources
                 if x["subject_key"]==row["subject_key"] and x["identity_kind"]==row["kind"]
                 and x.get("existing_person_id")==row["existing_person_id"]}
        receipts=c.execute("SELECT source_id,registration_key,consent_digest,source_kind FROM identity_enrollment_source WHERE identity_id=?",(identity_id,)).fetchall()
        if row["existing_person_id"] and not c.execute("SELECT 1 FROM people WHERE person_id=? AND status='active'",(row["existing_person_id"],)).fetchone():
            return False
        return bool(receipts) and all(tuple(x) in allowed for x in receipts)

    def _confirmed(self,c,scope,identity_id,*,person=True):
        row=self._row(c,scope,identity_id)
        if row["state"]!="confirmed" or (person and row["kind"]!="person") or not self._current_sources(c,scope,identity_id) or c.execute(
            "SELECT 1 FROM identity_enrollment_subject_hold WHERE project=? AND principal=? AND subject_key=?",
            (scope.project,scope.principal,row["subject_key"])).fetchone():
            raise PermissionError("current_confirmed_consent_required")
        return row

    def _event(self,c,identity_id,code,revision,ts):
        if not c.execute("SELECT 1 FROM identity_enrollment_event WHERE identity_id=? AND revision=? AND event_code=?",
                         (identity_id,revision,code)).fetchone():
            c.execute("INSERT INTO identity_enrollment_event(identity_id,event_code,revision,created_at) VALUES(?,?,?,?)",
                      (identity_id,code,revision,ts))

    def _minimal(self,row):
        return {"identity_id":row["identity_id"],"kind":row["kind"],"state":row["state"],"revision":row["revision"]}

    def _request(self,c,scope,key,body):
        key=opaque(key)
        fp=digest([grant_fingerprint(scope),body])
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
        if kind not in {"person","entity"} or kind!=source["identity_kind"]:
            raise ValueError("invalid_or_unauthorized_identity_kind")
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
            if namespace!=source.get("namespace") or opaque(external)!=source.get("external_id"):
                raise PermissionError("identifier_not_authorized")
            external=digest(external)
        elif "namespace" in source:
            raise ValueError("authorized_identifier_required")
        fp=digest(body)
        old=c.execute("""SELECT s.registration_digest,s.consent_digest,e.* FROM identity_enrollment_source s
            JOIN identity_enrollment e ON e.identity_id=s.identity_id WHERE s.project=? AND s.principal=?
            AND s.source_id=? AND s.registration_key=?""",(scope.project,scope.principal,source["source_id"],registration)).fetchone()
        if old:
            if old["subject_key"]!=source["subject_key"] or old["kind"]!=source["identity_kind"] or old["registration_digest"]!=fp or old["consent_digest"]!=digest(source["consent_ref"]):
                raise ValueError("registration_conflict")
            return {**self._minimal(old),"deduplicated":True}
        if c.execute("SELECT 1 FROM identity_enrollment_subject_hold WHERE project=? AND principal=? AND subject_key=?",
            (scope.project,scope.principal,source["subject_key"])).fetchone():
            raise PermissionError("subject_enrollment_retired_or_withdrawn")
        existing=source.get("existing_person_id")
        if existing:
            if kind!="person" or not c.execute("SELECT 1 FROM people WHERE person_id=? AND status='active'",(existing,)).fetchone():
                raise ValueError("existing_record_not_eligible")
            same=c.execute("""SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND existing_person_id=?
                AND state NOT IN ('merged','deleted','retired','withdrawn','declined')""",(scope.project,scope.principal,existing)).fetchall()
            if len(same)>1:
                raise ValueError("ambiguous_existing_enrollment")
            if same and (same[0]["normalized_label"]!=normalized or same[0]["subject_key"]!=source["subject_key"]):
                raise ValueError("existing_enrollment_label_conflict")
            if same and (not self._current_sources(c,scope,same[0]["identity_id"]) or
                         (same[0]["state"]=="candidate" and (not same[0]["expires_at"] or same[0]["expires_at"]<=stamp()))):
                raise PermissionError("existing_enrollment_consent_or_retention_changed")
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
            c.execute("""INSERT INTO identity_enrollment(identity_id,project,principal,kind,subject_key,display_label,
                normalized_label,state,revision,existing_person_id,created_at,updated_at,expires_at)
                VALUES(?,?,?,?,?,?,?,'candidate',0,?,?,?,?)""",
                (ident,scope.project,scope.principal,kind,source["subject_key"],original,normalized,existing,ts,ts,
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
            if not row["expires_at"] or row["expires_at"]<=stamp() or not self._current_sources(c,scope,identity_id):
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
            allowed=sorted({x["subject_key"] for x in scope.sources}|scope.privacy_subjects)
            if not allowed:
                rows=[]
            else:
                rows=c.execute("SELECT kind,state,COUNT(*) FROM identity_enrollment WHERE project=? AND principal=? AND subject_key IN ("+
                    ",".join("?" for _ in allowed)+") GROUP BY kind,state",(scope.project,scope.principal,*allowed)).fetchall()
            return {"schema":SCHEMA,"groups":[{"kind":x[0],"state":x[1],"count":x[2]} for x in rows],
                    "authorized_source_count":len(scope.sources),"legacy_people_not_certified":True,
                    "automatic_projection":False}

    def associate(self,scope,source_id,reference,participants):
        scope.require("associate")
        source=scope.source(source_id)
        reference=opaque(reference)
        if reference not in source["reference_ids"]:
            raise PermissionError("association_reference_not_authorized")
        reference=digest(reference)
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
                person=self._confirmed(c,scope,ident)
                allowed={source["subject_key"]} if role=="subject" else set(source["participant_subject_keys"])
                if person["subject_key"] not in allowed:
                    raise PermissionError("participant_not_authorized_for_reference")
            previous=c.execute("""SELECT identity_id FROM identity_enrollment_subject WHERE project=? AND source_id=?
                AND reference_digest=? AND role='subject' AND state='active'""",(scope.project,source["source_id"],reference)).fetchone()
            if previous and any(role=="subject" and ident!=previous[0] for ident,role in items):
                raise ValueError("subject_conflict_requires_correction")
            # Retired or withdrawn links cannot be silently restored by replay.
            for ident,role in items:
                prior=c.execute("""SELECT state,source_consent_digest FROM identity_enrollment_subject WHERE project=? AND principal=? AND source_id=?
                    AND reference_digest=? AND identity_id=? AND role=?""",(scope.project,scope.principal,source["source_id"],reference,ident,role)).fetchone()
                if prior and (prior[0]!="active" or prior[1]!=digest(source["consent_ref"])):
                    raise ValueError("association_requires_authorized_correction")
            ts=stamp()
            for ident,role in items:
                inserted=c.execute("""INSERT OR IGNORE INTO identity_enrollment_subject(
                    association_id,project,principal,source_id,reference_digest,identity_id,role,state,created_at,updated_at,source_consent_digest)
                    VALUES(?,?,?,?,?,?,?,'active',?,?,?)""",
                    ("assoc-"+uuid.uuid4().hex,scope.project,scope.principal,source["source_id"],reference,ident,role,ts,ts,digest(source["consent_ref"]))).rowcount
                if inserted:
                    c.execute("UPDATE identity_enrollment SET revision=revision+1,updated_at=? WHERE identity_id=?",(ts,ident))
                    self._event(c,ident,"explicit_association_added",self._row(c,scope,ident)["revision"],ts)
            return {"schema":SCHEMA,"participants":len(items),"subject_count":sum(r=="subject" for _,r in items),
                    "automatic_attribution":False,"downstream_projection":False}


    def add_alias(self,scope,identity_id,source_id,alias,revision,key):
        scope.require("alias")
        source=scope.source(source_id)
        original=label(alias)
        normalized=normalize(original)
        if original not in source["aliases"]:
            raise PermissionError("alias_not_explicitly_authorized")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["alias",identity_id,source_id,original,revision])
            if prior:
                return prior
            row=self._confirmed(c,scope,identity_id)
            if type(revision) is not int or row["revision"]!=revision or row["subject_key"]!=source["subject_key"]:
                raise ValueError("alias_revision_or_subject_conflict")
            conflict=c.execute("""SELECT identity_id FROM identity_enrollment_alias WHERE project=? AND normalized_alias=?
                AND state='active' AND identity_id<>? LIMIT 1""",(scope.project,normalized,identity_id)).fetchone()
            if conflict:
                raise ValueError("alias_collision_requires_review")
            existing=c.execute("""SELECT alias_id FROM identity_enrollment_alias WHERE identity_id=? AND normalized_alias=? AND state='active'""",
                (identity_id,normalized)).fetchone()
            if existing:
                return self._save(c,scope,key,fp,{"alias_id":existing[0],"deduplicated":True,"automatic_linking":False})
            ts=stamp()
            aid="enroll-alias-"+uuid.uuid4().hex
            c.execute("INSERT INTO identity_enrollment_alias VALUES(?,?,?,?,?,'active',?,?,?)",
                (aid,identity_id,scope.project,original,normalized,source_id,digest(source["consent_ref"]),ts))
            c.execute("UPDATE identity_enrollment SET revision=revision+1,updated_at=? WHERE identity_id=?",(ts,identity_id))
            self._event(c,identity_id,"alias_opt_in",revision+1,ts)
            return self._save(c,scope,key,fp,{"alias_id":aid,"revision":revision+1,"automatic_linking":False})

    def _merge_snapshot(self,c,scope,source_id,target_id):
        source=self._confirmed(c,scope,source_id)
        target=self._confirmed(c,scope,target_id)
        if source_id==target_id or source["subject_key"]!=target["subject_key"] or source["kind"]!=target["kind"]:
            raise ValueError("same_explicit_subject_required")
        if source["existing_person_id"]!=target["existing_person_id"]:
            raise ValueError("canonical_record_conflict")
        # No transfer of legacy profiles, assertions, permissions or aliases.
        if c.execute("SELECT 1 FROM identity_enrollment_correction WHERE state='applied' AND (source_identity_id IN (?,?) OR target_identity_id IN (?,?))",
            (source_id,target_id,source_id,target_id)).fetchone():
            raise ValueError("existing_correction_requires_split_first")
        members=[dict(x) for x in c.execute("""SELECT association_id,source_id,reference_digest,role,source_consent_digest FROM identity_enrollment_subject
            WHERE identity_id=? AND state='active' ORDER BY association_id LIMIT 101""",(source_id,))]
        if len(members)>100:
            raise ValueError("merge_scope_over_limit")
        for m in members:
            grant=scope.source(m["source_id"])
            if m["source_consent_digest"]!=digest(grant["consent_ref"]) or m["reference_digest"] not in {digest(x) for x in grant["reference_ids"]}:
                raise PermissionError("reference_permission_changed")
            allowed={grant["subject_key"]} if m["role"]=="subject" else set(grant["participant_subject_keys"])
            if target["subject_key"] not in allowed:
                raise PermissionError("target_reference_not_authorized")
            if c.execute("""SELECT 1 FROM identity_enrollment_subject WHERE identity_id=? AND source_id=? AND reference_digest=? AND role=?""",
                (target_id,m["source_id"],m["reference_digest"],m["role"])).fetchone():
                raise ValueError("duplicate_reference_requires_individual_correction")
        return {"source_identity_id":source_id,"target_identity_id":target_id,
            "source_revision":source["revision"],"target_revision":target["revision"],"members":members}

    def merge_preview(self,scope,source_id,target_id):
        scope.require("correct")
        with closing(self.store.connect()) as c:
            c.execute("BEGIN")
            snap=self._merge_snapshot(c,scope,source_id,target_id)
            return {"source_identity_id":source_id,"target_identity_id":target_id,
                "source_revision":snap["source_revision"],"target_revision":snap["target_revision"],
                "association_ids":[m["association_id"] for m in snap["members"]],
                "preview_token":digest(snap),"writes_performed":False,"legacy_profiles_modified":False}

    def merge(self,scope,source_id,target_id,preview_token,key):
        scope.require("correct")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["merge",source_id,target_id,preview_token])
            if prior:
                return prior
            snap=self._merge_snapshot(c,scope,source_id,target_id)
            if digest(snap)!=preview_token:
                raise ValueError("stale_merge_preview")
            ts=stamp()
            correction="correction-"+uuid.uuid4().hex
            c.execute("INSERT INTO identity_enrollment_correction VALUES(?,?,?,?,?,?,?,'applied',?,?)",
                (correction,scope.project,scope.principal,source_id,target_id,snap["source_revision"],snap["target_revision"],ts,ts))
            for m in snap["members"]:
                replacement="assoc-"+uuid.uuid4().hex
                c.execute("UPDATE identity_enrollment_subject SET state='superseded',updated_at=? WHERE association_id=?",(ts,m["association_id"]))
                c.execute("""INSERT INTO identity_enrollment_subject(
                    association_id,project,principal,source_id,reference_digest,identity_id,role,state,created_at,updated_at,source_consent_digest)
                    VALUES(?,?,?,?,?,?,?,'active',?,?,?)""",
                    (replacement,scope.project,scope.principal,m["source_id"],m["reference_digest"],target_id,m["role"],ts,ts,m["source_consent_digest"]))
                c.execute("INSERT INTO identity_enrollment_correction_member VALUES(?,?,?)",(correction,m["association_id"],replacement))
            c.execute("UPDATE identity_enrollment SET state='merged',revision=revision+1,updated_at=? WHERE identity_id=?",(ts,source_id))
            c.execute("UPDATE identity_enrollment SET revision=revision+1,updated_at=? WHERE identity_id=?",(ts,target_id))
            self._event(c,source_id,"merged_reference_correction",snap["source_revision"]+1,ts)
            self._event(c,target_id,"merge_target_correction",snap["target_revision"]+1,ts)
            return self._save(c,scope,key,fp,{"correction_id":correction,"references_corrected":len(snap["members"]),
                "legacy_profiles_modified":False,"source_provenance_preserved":True})

    def split(self,scope,correction_id,source_revision,target_revision,key):
        scope.require("correct")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["split",correction_id,source_revision,target_revision])
            if prior:
                return prior
            correction=c.execute("SELECT * FROM identity_enrollment_correction WHERE correction_id=? AND project=? AND principal=? AND state='applied'",
                (opaque(correction_id),scope.project,scope.principal)).fetchone()
            if not correction:
                raise KeyError("correction_not_found")
            sid,tid=correction["source_identity_id"],correction["target_identity_id"]
            source=self._row(c,scope,sid)
            target=self._confirmed(c,scope,tid)
            if (source["state"]!="merged" or not self._current_sources(c,scope,sid) or type(source_revision) is not int or type(target_revision) is not int
                or source_revision!=source["revision"] or target_revision!=target["revision"]
                or source_revision!=correction["source_revision"]+1 or target_revision!=correction["target_revision"]+1):
                raise ValueError("split_requires_unchanged_correction_and_consent")
            members=c.execute("""SELECT m.*,a.state AS original_state,b.state AS replacement_state,a.source_id,a.reference_digest,a.role,a.source_consent_digest
                FROM identity_enrollment_correction_member m
                JOIN identity_enrollment_subject a ON a.association_id=m.original_association_id
                JOIN identity_enrollment_subject b ON b.association_id=m.replacement_association_id
                WHERE m.correction_id=?""",(correction_id,)).fetchall()
            ts=stamp()
            for m in members:
                grant=scope.source(m["source_id"])
                if m["original_state"]!="superseded" or m["replacement_state"]!="active" or m["source_consent_digest"]!=digest(grant["consent_ref"]) or m["reference_digest"] not in {digest(x) for x in grant["reference_ids"]}:
                    raise ValueError("association_changed_or_consent_unavailable")
                allowed={grant["subject_key"]} if m["role"]=="subject" else set(grant["participant_subject_keys"])
                if source["subject_key"] not in allowed:
                    raise PermissionError("association_not_authorized")
                c.execute("UPDATE identity_enrollment_subject SET state='superseded',updated_at=? WHERE association_id=?",(ts,m["replacement_association_id"]))
                c.execute("UPDATE identity_enrollment_subject SET state='active',updated_at=? WHERE association_id=?",(ts,m["original_association_id"]))
            c.execute("UPDATE identity_enrollment SET state='confirmed',revision=revision+1,updated_at=? WHERE identity_id=?",(ts,sid))
            c.execute("UPDATE identity_enrollment SET revision=revision+1,updated_at=? WHERE identity_id=?",(ts,tid))
            c.execute("UPDATE identity_enrollment_correction SET state='reversed',updated_at=? WHERE correction_id=?",(ts,correction_id))
            self._event(c,sid,"split_restored",source_revision+1,ts)
            self._event(c,tid,"split_target_corrected",target_revision+1,ts)
            return self._save(c,scope,key,fp,{"correction_id":correction_id,"references_restored":len(members),
                "legacy_profiles_modified":False,"source_provenance_preserved":True})


    def _privacy_snapshot(self,c,scope,identity_id,action):
        if action not in {"retire","withdraw","delete"}:
            raise ValueError("invalid_privacy_action")
        row=self._row(c,scope,identity_id)
        subject=row["subject_key"]
        if subject not in scope.privacy_subjects:
            raise PermissionError("subject_privacy_authority_required")
        rows=c.execute("""SELECT identity_id,state,revision FROM identity_enrollment
            WHERE project=? AND principal=? AND subject_key=? ORDER BY identity_id LIMIT 101""",
            (scope.project,scope.principal,subject)).fetchall()
        if len(rows)>100:
            raise ValueError("privacy_scope_over_limit")
        return {"action":action,"subject_key":subject,"members":[dict(x) for x in rows]}

    def privacy_preview(self,scope,identity_id,action):
        scope.require("delete" if action=="delete" else "withdraw")
        with closing(self.store.connect()) as c:
            c.execute("BEGIN")
            snap=self._privacy_snapshot(c,scope,identity_id,action)
            return {"action":action,"members":snap["members"],"preview_token":digest(snap),
                    "scope":"one_subject_one_project_one_principal","legacy_data_modified":False,"writes_performed":False}

    def privacy_commit(self,scope,identity_id,action,preview_token,key):
        scope.require("delete" if action=="delete" else "withdraw")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["privacy",identity_id,action,preview_token])
            if prior:
                return prior
            snap=self._privacy_snapshot(c,scope,identity_id,action)
            if digest(snap)!=preview_token:
                raise ValueError("stale_privacy_preview")
            ts=stamp()
            state={"retire":"retired","withdraw":"withdrawn","delete":"deleted"}[action]
            prior_hold=c.execute("SELECT state FROM identity_enrollment_subject_hold WHERE project=? AND principal=? AND subject_key=?",
                (scope.project,scope.principal,snap["subject_key"])).fetchone()
            if prior_hold and {"retired":0,"withdrawn":1,"deleted":2}[prior_hold[0]]>{"retired":0,"withdrawn":1,"deleted":2}[state]:
                raise ValueError("terminal_privacy_state")
            c.execute("""INSERT INTO identity_enrollment_subject_hold VALUES(?,?,?,?,?,?)
                ON CONFLICT(project,principal,subject_key) DO UPDATE SET state=excluded.state,updated_at=excluded.updated_at""",
                (scope.project,scope.principal,snap["subject_key"],state,ts,ts))
            links=aliases=0
            for member in snap["members"]:
                ident=member["identity_id"]
                if member["state"]=="deleted":
                    continue
                links+=c.execute("UPDATE identity_enrollment_subject SET state='revoked',updated_at=? WHERE identity_id=? AND state='active'",(ts,ident)).rowcount
                aliases+=c.execute("UPDATE identity_enrollment_alias SET state='revoked' WHERE identity_id=? AND state='active'",(ident,)).rowcount
                c.execute("UPDATE identity_enrollment SET state=?,revision=revision+1,expires_at=NULL,updated_at=? WHERE identity_id=?",(state,ts,ident))
                if action=="delete":
                    c.execute("UPDATE identity_enrollment SET display_label=NULL,normalized_label=NULL,existing_person_id=NULL WHERE identity_id=?",(ident,))
                    c.execute("UPDATE identity_enrollment_alias SET alias_label=NULL,normalized_alias=NULL WHERE identity_id=?",(ident,))
                    # Keep only pseudonymous correction/source/identifier tombstones;
                    # no automatic recreation from old registration.
                    if c.execute("SELECT 1 FROM identity_enrollment WHERE identity_id=? AND (display_label IS NOT NULL OR normalized_label IS NOT NULL OR existing_person_id IS NOT NULL)",(ident,)).fetchone():
                        raise RuntimeError("identity_minimization_failed")
                    if c.execute("SELECT 1 FROM identity_enrollment_alias WHERE identity_id=? AND (alias_label IS NOT NULL OR normalized_alias IS NOT NULL)",(ident,)).fetchone():
                        raise RuntimeError("alias_minimization_failed")
                self._event(c,ident,"privacy_"+state,member["revision"]+1,ts)
            return self._save(c,scope,key,fp,{"state":state,"identities":len(snap["members"]),
                "active_associations_revoked":links,"active_aliases_revoked":aliases,
                "enrollment_label_minimized":action=="delete","pseudonymous_tombstones_retained":True,
                "legacy_profiles_sources_backups_deleted":False,"downstream_erasure_claimed":False})

    def expire_candidates(self,scope,*,limit=100):
        scope.require("expire")
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError("invalid_limit")
        allowed=sorted({x["subject_key"] for x in scope.sources}|scope.privacy_subjects)
        if not allowed:
            return {"expired":0,"more":False}
        ts=stamp()
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            rows=c.execute("""SELECT identity_id,revision FROM identity_enrollment WHERE project=? AND principal=?
                AND state='candidate' AND expires_at<=? AND subject_key IN ("""+",".join("?" for _ in allowed)+
                ") ORDER BY expires_at,identity_id LIMIT ?",(scope.project,scope.principal,ts,*allowed,limit+1)).fetchall()
            for ident,revision in rows[:limit]:
                c.execute("""UPDATE identity_enrollment SET state='declined',display_label=NULL,normalized_label=NULL,
                    existing_person_id=NULL,expires_at=NULL,revision=revision+1,updated_at=? WHERE identity_id=?""",(ts,ident))
                self._event(c,ident,"candidate_expired_minimized",revision+1,ts)
            return {"expired":min(len(rows),limit),"more":len(rows)>limit,"legacy_data_modified":False}

    def get(self,scope,identity_id):
        scope.require("view")
        with closing(self.store.connect()) as c:
            row=self._row(c,scope,identity_id)
            result=self._minimal(row)
            # Even an authorized viewer gets only minimal fields by default.
            if "view_label" in scope.actions and row["state"] in {"candidate","confirmed"} and self._current_sources(c,scope,identity_id):
                result["display_label"]=row["display_label"]
            return result

    def _import_rows(self,c,scope,bundle):
        fields(bundle,{"schema","records"})
        if bundle["schema"]!="MSC-IDENTITY-ENROLLMENT-IMPORT-1.0":
            raise ValueError("unsupported_import_schema")
        records=bundle["records"]
        if not isinstance(records,list) or not 1<=len(records)<=100:
            raise ValueError("invalid_import_size")
        seen=set()
        counts={"new_or_reconciled":0,"deduplicated":0}
        results=[]
        for body in records:
            if not isinstance(body,dict):
                raise ValueError("invalid_import_record")
            source=scope.source(body.get("source_id"))
            if source["kind"]!="authorized_import":
                raise PermissionError("import_source_not_authorized")
            registration=(source["source_id"],source["registration_key"])
            if registration in seen:
                raise ValueError("duplicate_import_registration")
            seen.add(registration)
            item=self._register(c,scope,body)
            counts["deduplicated" if item["deduplicated"] else "new_or_reconciled"]+=1
            results.append(item)
        return counts,results

    def import_preview(self,scope,bundle):
        scope.require("import")
        scope.require("enroll")
        # Use the same real validation under a transaction that is always rolled
        # back. No persistent record, event, request receipt or sequence change.
        with closing(self.store.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                counts,_=self._import_rows(c,scope,bundle)
            finally:
                c.rollback()
        return {"schema":SCHEMA,"counts":counts,"preview_token":digest([grant_fingerprint(scope),bundle]),"persistent_writes":False,
                "candidate_confirmation_granted":False}

    def import_commit(self,scope,bundle,preview_token,key):
        scope.require("import")
        scope.require("enroll")
        if preview_token!=digest([grant_fingerprint(scope),bundle]):
            raise ValueError("import_payload_or_grant_changed")
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["import",bundle])
            if prior:
                return prior
            counts,results=self._import_rows(c,scope,bundle)
            return self._save(c,scope,key,fp,{"schema":SCHEMA,"counts":counts,
                "identity_ids":[x["identity_id"] for x in results],"candidate_confirmation_granted":False,
                "downstream_projection":False})


    def rename(self,scope,identity_id,display_label,revision,key):
        scope.require("correct")
        original=label(display_label)
        normalized=normalize(original)
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            fp,prior=self._request(c,scope,key,["rename",identity_id,original,revision])
            if prior:
                return prior
            row=self._confirmed(c,scope,identity_id,person=False)
            if type(revision) is not int or row["revision"]!=revision:
                raise ValueError("stale_identity_revision")
            ts=stamp()
            c.execute("UPDATE identity_enrollment SET display_label=?,normalized_label=?,revision=revision+1,updated_at=? WHERE identity_id=?",
                (original,normalized,ts,identity_id))
            prior_event=c.execute("SELECT seq FROM identity_enrollment_event WHERE identity_id=? AND revision=? ORDER BY seq DESC LIMIT 1",
                (identity_id,revision)).fetchone()
            self._event(c,identity_id,"display_label_corrected",revision+1,ts)
            return self._save(c,scope,key,fp,{**self._minimal(self._row(c,scope,identity_id)),
                "previous_audit_event":prior_event[0] if prior_event else None})


    def import_checkpoint(self,scope,bundle,preview_token,batch_key,expected_index,limit=20):
        scope.require("import")
        scope.require("enroll")
        opaque(batch_key)
        if type(limit) is not int or not 1<=limit<=20 or type(expected_index) is not int or expected_index<0:
            raise ValueError("invalid_checkpoint")
        fields(bundle,{"schema","records"})
        if preview_token!=digest([grant_fingerprint(scope),bundle]) or bundle["schema"]!="MSC-IDENTITY-ENROLLMENT-IMPORT-1.0":
            raise ValueError("import_payload_changed")
        records=bundle["records"]
        if not isinstance(records,list) or not 1<=len(records)<=100:
            raise ValueError("invalid_import_size")
        # Entire bundle is validated before first durable checkpoint. Later
        # pages must present identical bytes and identical current grant.
        with closing(self.store.connect()) as c,c:
            c.execute("BEGIN IMMEDIATE")
            key=(scope.project,scope.principal,batch_key)
            row=c.execute("SELECT * FROM identity_enrollment_import_checkpoint WHERE project=? AND principal=? AND batch_key=?",key).fetchone()
            ts=stamp()
            gd=grant_fingerprint(scope)
            if row is None:
                if expected_index!=0:
                    raise ValueError("checkpoint_not_found")
                c.execute("SAVEPOINT validate_bundle")
                try:
                    self._import_rows(c,scope,bundle)
                finally:
                    c.execute("ROLLBACK TO validate_bundle")
                    c.execute("RELEASE validate_bundle")
                c.execute("INSERT INTO identity_enrollment_import_checkpoint VALUES(?,?,?,?,?,?,0,?,?)",
                    (*key,preview_token,gd,len(records),ts,ts))
                index=0
            else:
                if row["bundle_digest"]!=preview_token or row["grant_digest"]!=gd or row["total"]!=len(records):
                    raise ValueError("checkpoint_payload_or_grant_changed")
                index=row["next_index"]
            if expected_index>index:
                raise ValueError("checkpoint_position_conflict")
            if expected_index==index and index<len(records):
                end=min(index+limit,len(records))
                _,items=self._import_rows(c,scope,{"schema":bundle["schema"],"records":records[index:end]})
                for i,item in enumerate(items,index):
                    c.execute("INSERT INTO identity_enrollment_import_member VALUES(?,?,?,?,?,?)",
                        (*key,i,item["identity_id"],int(item["deduplicated"])))
                c.execute("UPDATE identity_enrollment_import_checkpoint SET next_index=?,updated_at=? WHERE project=? AND principal=? AND batch_key=?",
                    (end,ts,*key))
                index=end
            return {"schema":SCHEMA,"batch_key":batch_key,"next_index":index,"total":len(records),
                "complete":index==len(records),"remaining":len(records)-index,
                "confirmed":False,"downstream_projection":False}

    def review_enrollment_page(self,scope,*,state=None,limit=25,offset=0,snapshot=None):
        """Minimal scoped page with no labels and no cross-request snapshot claim."""
        from services.storage.msc_review_page import validate_page, project_page, MAX_REVIEW_ROWS
        scope.require("view")
        validate_page(scope.principal,limit,offset,snapshot)
        if state is not None and state not in STATES:
            raise ValueError("invalid_state")
        allowed=sorted({x["subject_key"] for x in scope.sources}|scope.privacy_subjects)
        rows=[]
        if allowed:
            with closing(self.store.connect()) as c:
                c.execute("BEGIN")
                sql=("SELECT identity_id,kind,state,revision,updated_at FROM identity_enrollment "
                     "WHERE project=? AND principal=? AND subject_key IN ("+
                     ",".join("?" for _ in allowed)+")")
                args=[scope.project,scope.principal,*allowed]
                if state is not None:
                    sql+=" AND state=?"
                    args.append(state)
                rows=c.execute(sql+" ORDER BY identity_id LIMIT ?",(*args,MAX_REVIEW_ROWS+1)).fetchall()
        return project_page([dict(row) for row in rows],
                            scope=["identity",grant_fingerprint(scope),state],
                            limit=limit,offset=offset,snapshot=snapshot)

    def page(self,scope,*,after="",limit=50,state=None,export=False):
        scope.require("view")
        if type(limit) is not int or not 1<=limit<=100 or not isinstance(after,str) or (after and not KEY.fullmatch(after)):
            raise ValueError("invalid_page")
        if state is not None and state not in STATES:
            raise ValueError("invalid_state")
        allowed=sorted({x["subject_key"] for x in scope.sources}|scope.privacy_subjects)
        if not allowed:
            return {"schema":SCHEMA,"items":[],"next_after":None,"complete":True}
        with closing(self.store.connect()) as c:
            c.execute("BEGIN")
            sql="SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND identity_id>? AND subject_key IN ("+",".join("?" for _ in allowed)+")"
            args=[scope.project,scope.principal,after,*allowed]
            if state:
                sql+=" AND state=?"
                args.append(state)
            rows=c.execute(sql+" ORDER BY identity_id LIMIT ?",(*args,limit+1)).fetchall()
            items=[]
            for row in rows[:limit]:
                item=self._minimal(row)
                if not export and "view_label" in scope.actions and row["state"] in {"candidate","confirmed"} and self._current_sources(c,scope,row["identity_id"]):
                    item["display_label"]=row["display_label"]
                items.append(item)
            return {"schema":SCHEMA,"items":items,"next_after":rows[limit-1]["identity_id"] if len(rows)>limit else None,
                "complete":len(rows)<=limit,"redacted_export":export,"snapshot_across_pages":False}

    def validate_reference(self,scope,source_id,reference,*,expected_subject_id=None,expected_subject_revision=None,expected_review_sha256=None):
        """Read-only, exact association validation; never assign fallback IDs."""
        pinned=expected_subject_id is not None or expected_subject_revision is not None
        if expected_review_sha256 is not None and (not pinned
                or type(expected_review_sha256) is not str
                or not re.fullmatch(r"[0-9a-f]{64}",expected_review_sha256)):
            raise ValueError("invalid_reference_review_digest")
        if pinned:
            opaque(expected_subject_id)
            if type(expected_subject_revision) is not int or expected_subject_revision<0:
                raise ValueError("invalid_reference_review_revision")
        scope.require("validate_reference")
        source=scope.source(source_id)
        if opaque(reference) not in source["reference_ids"]:
            raise PermissionError("reference_not_authorized")
        with closing(self.store.connect()) as c:
            c.execute("BEGIN")
            rows=c.execute("""SELECT identity_id,role,state,source_consent_digest FROM identity_enrollment_subject
                WHERE project=? AND principal=? AND source_id=? AND reference_digest=?
                ORDER BY identity_id,role LIMIT 101""",(scope.project,scope.principal,source_id,digest(reference))).fetchall()
            if len(rows)>100:
                return {"state":"held","reason":"association_limit_exceeded","subjects":[],"participants":[]}
            active=[]
            reviewed_members=[]
            blocked=0
            for row in rows:
                if row["state"]!="active":
                    if row["state"]=="revoked":
                        blocked+=1
                    continue
                try:
                    if row["role"] not in {"subject","participant"} or row["source_consent_digest"]!=digest(source["consent_ref"]):
                        raise PermissionError()
                    person=self._confirmed(c,scope,row["identity_id"])
                    if person["existing_person_id"] is not None and c.execute(
                        "SELECT 1 FROM people WHERE person_id=? AND status='active'",(person["existing_person_id"],)).fetchone() is None:
                        raise PermissionError()
                    allowed={source["subject_key"]} if row["role"]=="subject" else set(source["participant_subject_keys"])
                    if person["subject_key"] not in allowed:
                        raise PermissionError()
                    active.append((row["identity_id"],row["role"]))
                    reviewed_members.append((row["identity_id"],row["role"],person["revision"]))
                except (PermissionError,KeyError):
                    blocked+=1
            subjects=sorted({i for i,r in active if r=="subject"})
            participants=sorted({i for i,r in active if r=="participant"})
            if blocked or len(subjects)>1:
                return {"state":"held","reason":"revoked_or_unverified_reference","subjects":[],"participants":[]}
            if pinned:
                if subjects!=[expected_subject_id]:
                    return {"state":"held","reason":"reference_review_changed","subjects":[],"participants":[]}
                # Same read snapshot as the association verification above.
                subject=self._confirmed(c,scope,expected_subject_id)
                if subject["revision"]!=expected_subject_revision:
                    return {"state":"held","reason":"reference_review_changed","subjects":[],"participants":[]}
                # Pin the complete verified membership and member revisions,
                # not merely the primary subject. Nothing about the members
                # is projected into the review receipt.
                proof=digest(["identity-reference-review-v2",
                    scope.project,scope.principal,source_id,digest(reference),
                    expected_subject_id,expected_subject_revision,grant_fingerprint(scope),
                    reviewed_members])
                if expected_review_sha256 is not None and expected_review_sha256!=proof:
                    return {"state":"held","reason":"reference_review_changed",
                            "subjects":[],"participants":[]}
                return {"state":"review_required","review_sha256":proof,
                    "prior_review_matches":expected_review_sha256 is not None,
                    "read_only":True,"downstream_projection":False,
                    "grants_authority":False}
            return {"state":"confirmed" if active else "unresolved","subjects":subjects,"participants":participants,
                "primary_subject":subjects[0] if len(subjects)==1 else None,"fallback_used":False,
                "legacy_projection_permitted":False,"confirmed_scoped_binding":bool(active),
                "grants_authority":False,"scope":{"project":scope.project,"source_id":source_id}}

    def reconciliation(self,scope):
        scope.require("view")
        allowed=sorted({x["subject_key"] for x in scope.sources}|scope.privacy_subjects)
        counts={"candidate":0,"confirmed":0,"declined":0,"withdrawn":0,"retired":0,"deleted":0,"merged":0,"legacy_unknown":0}
        eligible=0
        oldest=None
        expired=0
        with closing(self.store.connect()) as c:
            c.execute("BEGIN")
            if allowed:
                rows=c.execute("SELECT * FROM identity_enrollment WHERE project=? AND principal=? AND subject_key IN ("+
                    ",".join("?" for _ in allowed)+")",(scope.project,scope.principal,*allowed))
                now=datetime.now(timezone.utc)
                for row in rows:
                    state=row["state"]
                    counts[state if state in STATES else "legacy_unknown"]+=1
                    if state=="candidate":
                        try:
                            age=max(0,int((now-datetime.fromisoformat(row["created_at"])).total_seconds()))
                            oldest=age if oldest is None else max(oldest,age)
                            expired+=int(bool(row["expires_at"] and row["expires_at"]<=stamp()))
                        except (ValueError,TypeError):
                            pass
                    if state=="confirmed":
                        try:
                            self._confirmed(c,scope,row["identity_id"],person=False)
                            eligible+=1
                        except (PermissionError,KeyError):
                            pass
            return {"schema":"MSC-IDENTITY-RECONCILIATION-1.0","counts":counts,"total":sum(counts.values()),
                "current_confirmed":eligible,"confirmed_held":counts["confirmed"]-eligible,
                "oldest_candidate_seconds":oldest,"expired_candidates":expired,"captured_at":stamp(),
                "legacy_certified":False,"writes_performed":False}
