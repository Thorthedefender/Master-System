"""Deterministic, permission-scoped technical semantic staging.

No free text extraction, personal attributes, model-generated summaries, external
parser or downstream transfer. Grants attest to exact bytes and typed technical
subjects. The original authorized technical bytes are preserved until deletion.
"""
from contextlib import closing
from dataclasses import dataclass
from datetime import date
import base64
import binascii
import csv
import hashlib
import hmac
import json
import os
import re
import time
import sqlite3

from services.identity.msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-TECHNICAL-SEMANTIC-1.0"
NORMALIZATION="utf8-lf-view-v1"
CONFIG="technical-lines-v1/"+NORMALIZATION
MAX_BYTES=65536
MAX_LINES=256
MAX_LINE=1024
TIME_BUDGET=0.5
CLASSES={"technical_manifest","technical_measurement","protected_review"}
FORMATS={"jsonl","csv","fact_lines"}
PROPERTIES={"version","status","enabled","component_count","port_count"}
ACTIONS={"stage","review","view","remove","index"}
KEY_FIELDS={"source_id","source_revision"}
VERSION=re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,8}){0,3}\Z")
SHA=re.compile(r"[a-f0-9]{64}\Z")


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _day(value):
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
        raise ValueError("invalid_retention_date")
    return value


@dataclass(frozen=True)
class SemanticScope:
    project: str
    principal: str
    actions: frozenset
    sources: dict

    def require(self,action):
        if action not in self.actions:
            raise PermissionError("semantic_action_denied")


def authorize(header,project):
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("semantic_auth_required")
    token=_sha(header[7:].encode())
    try:
        grants=json.loads(os.getenv("MSC_TECHNICAL_SEMANTIC_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>100:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and g.get("project")==project
            and isinstance(g.get("token_sha256"),str) and hmac.compare_digest(g["token_sha256"],token)]
        if len(matches)!=1:
            raise PermissionError("semantic_auth_required")
        g=matches[0]
        principal=opaque(g["principal"])
        if not isinstance(g["actions"],list) or any(a not in ACTIONS for a in g["actions"]):
            raise ValueError()
        if not isinstance(g["sources"],list) or len(g["sources"])>100:
            raise ValueError()
        sources={}
        for s in g["sources"]:
            fields(s,KEY_FIELDS|{"sha256","source_class","format","permission_ref","retain_until","subjects"},
                {"supersedes_revision"})
            key=tuple(opaque(s[k]) for k in ("source_id","source_revision"))
            if key in sources or not isinstance(s["sha256"],str) or not SHA.fullmatch(s["sha256"]):
                raise ValueError()
            if s["source_class"] not in CLASSES:
                raise ValueError()
            fmt=opaque(s["format"])
            if not isinstance(s["subjects"],list) or len(s["subjects"])>256:
                raise ValueError()
            subjects={}
            for subject in s["subjects"]:
                fields(subject,{"id","kind"})
                ident=opaque(subject["id"])
                if ident in subjects or subject["kind"] not in ("service","package","artifact"):
                    raise ValueError()
                subjects[ident]=subject["kind"]
            prior=s.get("supersedes_revision")
            if prior is not None:
                opaque(prior)
                if prior==key[1]:
                    raise ValueError()
            sources[key]={"sha256":s["sha256"],"source_class":s["source_class"],"format":fmt,
                "permission_digest":digest(opaque(s["permission_ref"])),"retain_until":_day(s["retain_until"]),
                "subjects":subjects,"supersedes_revision":prior}
        return SemanticScope(project,principal,frozenset(g["actions"]),sources)
    except (ValueError,TypeError,KeyError,RecursionError):
        raise PermissionError("semantic_grant_invalid") from None


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_semantic_source(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            source_revision TEXT NOT NULL, grant_digest TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            source_class TEXT NOT NULL, format TEXT NOT NULL, config TEXT NOT NULL,
            retain_until TEXT NOT NULL, raw BLOB, disposition TEXT NOT NULL, reason TEXT NOT NULL,
            chunk_json TEXT NOT NULL, created_at TEXT NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,source_revision)
        );
        CREATE TABLE IF NOT EXISTS technical_semantic_candidate(
            candidate_id TEXT PRIMARY KEY, project TEXT NOT NULL, principal TEXT NOT NULL,
            source_id TEXT NOT NULL, source_revision TEXT NOT NULL, content_id TEXT NOT NULL,
            subject_id TEXT NOT NULL, property TEXT NOT NULL, value_json TEXT NOT NULL,
            start_byte INTEGER NOT NULL, end_byte INTEGER NOT NULL, span_sha256 TEXT NOT NULL,
            transformation TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL,
            revision INTEGER NOT NULL, created_at TEXT NOT NULL, changed_at TEXT NOT NULL,
            FOREIGN KEY(project,principal,source_id,source_revision)
                REFERENCES technical_semantic_source(project,principal,source_id,source_revision)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_semantic_scope_content
            ON technical_semantic_candidate(project,principal,content_id,status);
        CREATE INDEX IF NOT EXISTS idx_technical_semantic_source_candidates
            ON technical_semantic_candidate(project,principal,source_id,source_revision);
        CREATE TABLE IF NOT EXISTS technical_semantic_review(
            candidate_id TEXT NOT NULL, revision INTEGER NOT NULL, outcome TEXT NOT NULL,
            reason TEXT NOT NULL, recorded_at TEXT NOT NULL,
            PRIMARY KEY(candidate_id,revision),
            FOREIGN KEY(candidate_id) REFERENCES technical_semantic_candidate(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS technical_semantic_receipt(
            candidate_id TEXT NOT NULL, operation_key TEXT NOT NULL, request_digest TEXT NOT NULL,
            receipt_json TEXT NOT NULL, PRIMARY KEY(candidate_id,operation_key),
            FOREIGN KEY(candidate_id) REFERENCES technical_semantic_candidate(candidate_id)
        );
        CREATE TABLE IF NOT EXISTS technical_semantic_index_generation(
            project TEXT NOT NULL, principal TEXT NOT NULL, scope_digest TEXT NOT NULL,
            generation TEXT NOT NULL, config TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,scope_digest)
        );
        CREATE TABLE IF NOT EXISTS technical_semantic_index_entry(
            project TEXT NOT NULL, principal TEXT NOT NULL, scope_digest TEXT NOT NULL,
            generation TEXT NOT NULL, candidate_id TEXT NOT NULL, candidate_revision INTEGER NOT NULL,
            content_id TEXT NOT NULL, subject_id TEXT NOT NULL, property TEXT NOT NULL,
            PRIMARY KEY(project,principal,scope_digest,candidate_id),
            FOREIGN KEY(candidate_id) REFERENCES technical_semantic_candidate(candidate_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_semantic_lookup
            ON technical_semantic_index_entry(project,principal,scope_digest,subject_id,property);
        CREATE TABLE IF NOT EXISTS technical_semantic_attempt(
            project TEXT NOT NULL, principal TEXT NOT NULL, source_id TEXT NOT NULL,
            source_revision TEXT NOT NULL, grant_digest TEXT NOT NULL, attempts INTEGER NOT NULL,
            state TEXT NOT NULL, reason TEXT NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,source_revision,grant_digest)
        );
        COMMIT;
    """)


class Abstain(ValueError):
    pass


def _fact(obj,subjects):
    fields(obj,{"subject","property","value"})
    subject=opaque(obj["subject"])
    prop=obj["property"]
    if subject not in subjects or not isinstance(prop,str) or prop not in PROPERTIES:
        raise Abstain("unsupported_or_ungranted_fact")
    value=obj["value"]
    valid=(prop=="version" and isinstance(value,str) and VERSION.fullmatch(value)
        or prop=="status" and isinstance(value,str) and value in ("ready","disabled","degraded","unknown")
        or prop=="enabled" and type(value) is bool
        or prop in ("component_count","port_count") and type(value) is int and 0<=value<=1000000)
    if not valid:
        raise Abstain("unsupported_fact_value")
    return subject,prop,value


def _pairs(items):
    result={}
    for key,val in items:
        if key in result:
            raise Abstain("duplicate_json_key")
        result[key]=val
    return result


def _parse_line(line,fmt,subjects):
    text=line.decode("utf-8")
    if fmt=="jsonl":
        obj=json.loads(text,object_pairs_hook=_pairs)
    else:
        if fmt=="csv":
            parts=next(csv.reader([text],strict=True))
        else:
            parts=text.split("\t")
        if len(parts)!=3:
            raise Abstain("invalid_structured_row")
        subject,prop,value=parts
        if prop in ("component_count","port_count"):
            if not re.fullmatch(r"0|[1-9][0-9]{0,6}",value):
                raise Abstain("unsupported_fact_value")
            value=int(value)
        elif prop=="enabled":
            if value not in ("true","false"):
                raise Abstain("unsupported_fact_value")
            value=value=="true"
        obj={"subject":subject,"property":prop,"value":value}
    return _fact(obj,subjects)


def extract(raw,grant,*,clock=time.monotonic):
    """Return original-byte spans; normalized line endings are a parsing view only."""
    if type(raw) is not bytes or len(raw)>MAX_BYTES:
        raise Abstain("source_size_limit")
    if grant["source_class"]=="protected_review":
        raise Abstain("protected_review_required")
    fmt=grant["format"]
    if fmt not in FORMATS:
        raise Abstain("parser_unsupported")
    started=clock()
    # Only CR/LF line separators are supported. Source bytes are not rewritten.
    lines=raw.splitlines(keepends=True)
    if len(lines)>MAX_LINES:
        raise Abstain("source_line_limit")
    units=[]
    bounds=[]
    offset=0
    for index,line in enumerate(lines):
        if clock()-started>TIME_BUDGET:
            raise Abstain("extraction_time_budget")
        start=offset
        offset+=len(line)
        if len(line)>MAX_LINE:
            raise Abstain("source_line_size_limit")
        bounds.append((start,offset))
        span=line.rstrip(b"\r\n")
        if not span.strip():
            continue
        if fmt=="csv" and index==0 and span==b"subject,property,value":
            continue
        try:
            subject,prop,value=_parse_line(span,fmt,grant["subjects"])
        except Abstain:
            raise
        except (ValueError,TypeError,UnicodeError,RecursionError,csv.Error,StopIteration):
            raise Abstain("malformed_or_unsupported_source") from None
        units.append({"subject":subject,"property":prop,"value":value,"start":start,"end":start+len(span),
            "span_sha256":_sha(span),"transformation":"structured_projection" if fmt!="fact_lines" else "exact_structured_quote"})
    if not units:
        raise Abstain("empty_or_nonextractable")
    chunks=[]
    # Overlapping deterministic 16-line windows, stride 14. Units are extracted
    # once from original offsets, never once per overlapping chunk.
    source_hash=_sha(raw)
    for i in range(0,len(bounds),14):
        if clock()-started>TIME_BUDGET:
            raise Abstain("extraction_time_budget")
        start,end=bounds[i][0],bounds[min(i+15,len(bounds)-1)][1]
        chunks.append({"start":start,"end":end,"chunk_id":digest([CONFIG,source_hash,start,end])})
        if i+16>=len(bounds):
            break
    return units,chunks


def _key(body):
    return tuple(opaque(body[k]) for k in ("source_id","source_revision"))


def _grant(scope,key):
    if key not in scope.sources:
        raise PermissionError("semantic_source_not_authorized")
    return scope.sources[key]


def _source(c,scope,key):
    grant=_grant(scope,key)
    row=c.execute("""SELECT * FROM technical_semantic_source WHERE project=? AND principal=?
        AND source_id=? AND source_revision=?""",(scope.project,scope.principal,*key)).fetchone()
    if row is None:
        return None
    row=dict(row)
    if (row["grant_digest"]!=digest(grant) or row["source_sha256"]!=grant["sha256"]
        or row["retain_until"]!=grant["retain_until"] or row["config"]!=CONFIG
        or row["source_class"]!=grant["source_class"] or row["format"]!=grant["format"]):
        raise PermissionError("semantic_grant_changed")
    return row


def _current(row,today):
    return row is not None and row["disposition"]=="staged" and today<row["retain_until"] and row["raw"] is not None


def _content_id(scope,unit):
    return "fact-"+digest([SCHEMA,scope.project,scope.principal,unit["subject"],unit["property"],unit["value"]])


def _candidate_id(scope,key,grant,unit):
    return "sem-"+digest([SCHEMA,CONFIG,scope.project,scope.principal,key,grant["sha256"],
        unit["start"],unit["end"],unit["transformation"],unit["span_sha256"]])


def stage(store,scope,body):
    scope.require("stage")
    fields(body,KEY_FIELDS|{"content_base64","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=_key(body)
    grant=_grant(scope,key)
    encoded=body["content_base64"]
    if not isinstance(encoded,str) or len(encoded)>((MAX_BYTES+2)//3)*4:
        raise ValueError("source_size_limit")
    try:
        raw=base64.b64decode(encoded,validate=True)
    except (ValueError,binascii.Error):
        raise ValueError("invalid_source_encoding") from None
    if len(raw)>MAX_BYTES or _sha(raw)!=grant["sha256"]:
        raise PermissionError("semantic_source_hash_mismatch")
    now=stamp()
    if now[:10]>=grant["retain_until"]:
        raise PermissionError("semantic_retention_expired")
    try:
        units,chunks=extract(raw,grant)
        disposition,reason="staged","explicit_technical_units"
    except Abstain as exc:
        units,chunks=[],[]
        reason=str(exc)
        disposition="empty" if reason=="empty_or_nonextractable" else "held"
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        previous=_source(c,scope,key)
        if previous:
            if previous["disposition"]=="staged" and (type(previous["raw"]) is not bytes or _sha(previous["raw"])!=grant["sha256"]):
                raise ValueError("semantic_source_integrity_hold")
            return {"schema":SCHEMA,"disposition":previous["disposition"],"reason":previous["reason"],"replay":True}
        prior=grant["supersedes_revision"]
        if prior is not None:
            old=_source(c,scope,(key[0],prior))
            if old is None or old["disposition"] not in ("staged","held","empty"):
                raise ValueError("semantic_prior_revision_not_current")
        # A distinct source revision cannot silently replace or coexist with a
        # current revision of the same source.
        existing=c.execute("""SELECT source_revision FROM technical_semantic_source WHERE project=? AND principal=?
            AND source_id=? AND disposition IN ('staged','held','empty')""",(scope.project,scope.principal,key[0])).fetchall()
        if any(r[0]!=prior for r in existing):
            raise ValueError("semantic_explicit_supersession_required")
        c.execute("INSERT INTO technical_semantic_source VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (scope.project,scope.principal,*key,digest(grant),grant["sha256"],grant["source_class"],grant["format"],
             CONFIG,grant["retain_until"],raw if disposition=="staged" else None,disposition,reason,
             json.dumps(chunks,separators=(",",":")),now,now))
        if prior is not None:
            c.execute("""UPDATE technical_semantic_source SET disposition='superseded',reason='explicit_revision',changed_at=?
                WHERE project=? AND principal=? AND source_id=? AND source_revision=?""",
                (now,scope.project,scope.principal,key[0],prior))
        for unit in units:
            cid=_candidate_id(scope,key,grant,unit)
            content_id=_content_id(scope,unit)
            c.execute("INSERT INTO technical_semantic_candidate VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (cid,scope.project,scope.principal,*key,content_id,unit["subject"],unit["property"],
                 json.dumps(unit["value"],separators=(",",":")),unit["start"],unit["end"],unit["span_sha256"],
                 unit["transformation"],"pending","awaiting_explicit_review",1,now,now))
            c.execute("INSERT INTO technical_semantic_review VALUES(?,?,?,?,?)",
                (cid,1,"pending","awaiting_explicit_review",now))
        return {"schema":SCHEMA,"disposition":disposition,"reason":reason,"replay":False,
            "source_units":len(units),"chunk_count":len(chunks),"config":CONFIG,"normalization":NORMALIZATION,
            "automatic_accepted":0,"raw_preserved":disposition=="staged"}


def _supported(scope,key,grant,source,row,*,verified_raw=False):
    raw=source["raw"]
    if type(raw) is not bytes or (not verified_raw and _sha(raw)!=grant["sha256"]):
        return False
    start,end=row["start_byte"],row["end_byte"]
    if type(start) is not int or type(end) is not int or not 0<=start<end<=len(raw):
        return False
    span=raw[start:end]
    try:
        # Verify a whole line, not a substring that could change its meaning.
        if start and raw[start-1:start] not in (b"\r",b"\n"):
            return False
        if end<len(raw) and raw[end:end+1] not in (b"\r",b"\n"):
            return False
        subject,prop,value=_parse_line(span,grant["format"],grant["subjects"])
        unit={"subject":subject,"property":prop,"value":value,"start":start,"end":end,
            "span_sha256":_sha(span),"transformation":"exact_structured_quote" if grant["format"]=="fact_lines" else "structured_projection"}
        return (row["candidate_id"]==_candidate_id(scope,key,grant,unit)
            and row["content_id"]==_content_id(scope,unit) and row["span_sha256"]==unit["span_sha256"]
            and row["transformation"]==unit["transformation"] and row["subject_id"]==subject
            and row["property"]==prop and json.loads(row["value_json"])==value
            and type(json.loads(row["value_json"])) is type(value))
    except (ValueError,TypeError,UnicodeError,RecursionError,csv.Error,StopIteration):
        return False


def _rows(c,scope,today):
    for key,grant in sorted(scope.sources.items()):
        try:
            source=_source(c,scope,key)
        except PermissionError:
            continue
        if not _current(source,today) or type(source["raw"]) is not bytes or _sha(source["raw"])!=grant["sha256"]:
            continue
        for row in c.execute("""SELECT * FROM technical_semantic_candidate WHERE project=? AND principal=?
            AND source_id=? AND source_revision=? ORDER BY candidate_id""",(scope.project,scope.principal,*key)):
            row=dict(row)
            event=c.execute("SELECT outcome,reason,recorded_at FROM technical_semantic_review WHERE candidate_id=? AND revision=?",
                (row["candidate_id"],row["revision"])).fetchone()
            if event and tuple(event)==(row["status"],row["reason"],row["changed_at"]) and _supported(scope,key,grant,source,row,verified_raw=True):
                yield key,source,row


def _conflict(c,scope,row,today):
    # Namespace-wide negative fence; no conflicting value or identity is
    # disclosed from another credential. Exclude stale/expired/deleted rows.
    return c.execute("""SELECT 1 FROM technical_semantic_candidate x JOIN technical_semantic_source s
        ON s.project=x.project AND s.principal=x.principal AND s.source_id=x.source_id AND s.source_revision=x.source_revision
        WHERE x.project=? AND x.principal=? AND x.subject_id=? AND x.property=? AND x.content_id<>?
        AND x.status IN ('pending','accepted') AND s.disposition='staged' AND s.retain_until>? LIMIT 1""",
        (scope.project,scope.principal,row["subject_id"],row["property"],row["content_id"],today)).fetchone() is not None


def _public(key,row):
    return {"candidate_id":row["candidate_id"],"content_id":row["content_id"],"source_id":key[0],
        "source_revision":key[1],"subject":row["subject_id"],"property":row["property"],"value":json.loads(row["value_json"]),
        "start_byte":row["start_byte"],"end_byte":row["end_byte"],"span_sha256":row["span_sha256"],
        "transformation":row["transformation"],"status":row["status"],"reason":row["reason"],
        "revision":row["revision"],"extraction_quality":"exact_structural_support",
        "truth_confidence":None,"config":CONFIG,"normalization":NORMALIZATION}


def _selected(c,scope,body,today):
    key=_key(body)
    _grant(scope,key)
    cid=opaque(body["candidate_id"])
    for k,source,row in _rows(c,scope,today):
        if k==key and row["candidate_id"]==cid:
            return k,source,row
    raise PermissionError("semantic_candidate_unavailable")


def preview(store,scope,body):
    scope.require("review")
    fields(body,KEY_FIELDS|{"candidate_id","action"})
    if body["action"] not in ("accept","decline"):
        raise ValueError("invalid_semantic_review")
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        key,source,row=_selected(c,scope,body,today)
        conflict=_conflict(c,scope,row,today)
        exact=0
        near=0
        for _,_,other in _rows(c,scope,today):
            if other["candidate_id"]==row["candidate_id"]:
                continue
            if other["content_id"]==row["content_id"]:
                exact+=1
            elif (other["subject_id"],other["property"])==(row["subject_id"],row["property"]):
                near+=1
        token=digest([SCHEMA,scope.project,scope.principal,key,source["grant_digest"],row["candidate_id"],
            row["revision"],row["changed_at"],body["action"],conflict])
        return {**_public(key,row),"action":body["action"],"preview_token":token,
            "conflict_hold":conflict,"exact_duplicate_count":exact,"possible_conflicting_count":near,
            "automatic_merge":False}


def review(store,scope,body):
    scope.require("review")
    fields(body,KEY_FIELDS|{"candidate_id","action","revision","preview_token","confirm"},{"operation_key"})
    action=body["action"]
    if action not in ("accept","decline") or body["confirm"] is not True or type(body["revision"]) is not int:
        raise ValueError("invalid_semantic_review")
    now=stamp()
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        key,source,row=_selected(c,scope,body,now[:10])
        operation=opaque(body.get("operation_key",body["preview_token"]))
        request_digest=digest([SCHEMA,scope.project,scope.principal,key,source["grant_digest"],
            row["candidate_id"],action,body["revision"],body["preview_token"]])
        previous=c.execute("SELECT request_digest,receipt_json FROM technical_semantic_receipt WHERE candidate_id=? AND operation_key=?",
            (row["candidate_id"],operation)).fetchone()
        if previous:
            if previous["request_digest"]!=request_digest:
                raise ValueError("semantic_operation_key_conflict")
            return {**json.loads(previous["receipt_json"]),"idempotent_replay":True}
        conflict=_conflict(c,scope,row,now[:10])
        token=digest([SCHEMA,scope.project,scope.principal,key,source["grant_digest"],row["candidate_id"],
            row["revision"],row["changed_at"],action,conflict])
        if token!=opaque(body["preview_token"]) or row["revision"]!=body["revision"] or row["status"]!="pending":
            raise ValueError("semantic_preview_or_revision_changed")
        if action=="accept" and conflict:
            raise ValueError("semantic_conflict_requires_resolution")
        status="accepted" if action=="accept" else "declined"
        reason="explicit_"+action
        rev=row["revision"]+1
        c.execute("UPDATE technical_semantic_candidate SET status=?,reason=?,revision=?,changed_at=? WHERE candidate_id=?",
            (status,reason,rev,now,row["candidate_id"]))
        c.execute("INSERT INTO technical_semantic_review VALUES(?,?,?,?,?)",(row["candidate_id"],rev,status,reason,now))
        receipt={**_public(key,{**row,"status":status,"reason":reason,"revision":rev}),"automatic_accepted":False}
        c.execute("INSERT INTO technical_semantic_receipt VALUES(?,?,?,?)",
            (row["candidate_id"],operation,request_digest,json.dumps(receipt,sort_keys=True,separators=(",",":"))))
        return {**receipt,"idempotent_replay":False}


def _purge(c,scope,key,reason):
    args=(scope.project,scope.principal,*key)
    c.execute("""DELETE FROM technical_semantic_receipt WHERE candidate_id IN (SELECT candidate_id
        FROM technical_semantic_candidate WHERE project=? AND principal=? AND source_id=? AND source_revision=?)""",args)
    c.execute("""DELETE FROM technical_semantic_review WHERE candidate_id IN (SELECT candidate_id
        FROM technical_semantic_candidate WHERE project=? AND principal=? AND source_id=? AND source_revision=?)""",args)
    count=c.execute("DELETE FROM technical_semantic_candidate WHERE project=? AND principal=? AND source_id=? AND source_revision=?",args).rowcount
    c.execute("""UPDATE technical_semantic_source SET raw=NULL,chunk_json='[]',disposition='deleted',
        reason=?,changed_at=? WHERE project=? AND principal=? AND source_id=? AND source_revision=?""",(reason,stamp(),*args))
    return count


def remove(store,scope,body):
    scope.require("remove")
    fields(body,KEY_FIELDS|{"confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=_key(body)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        source=_source(c,scope,key)
        if source is None:
            raise KeyError("semantic_source_not_found")
        count=_purge(c,scope,key,"explicit_removal")
        return {"schema":SCHEMA,"removed_candidate_rows":count,"raw_removed":True,
            "tombstone_retained":True,"physical_erasure_verified":False}


def expire(store,scope,body):
    scope.require("remove")
    fields(body,{"confirm","limit"})
    if body["confirm"] is not True or type(body["limit"]) is not int or not 1<=body["limit"]<=100:
        raise ValueError("invalid_expiration_request")
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        due=[]
        for key in sorted(scope.sources):
            row=_source(c,scope,key)
            if row and row["disposition"]!="deleted" and row["retain_until"]<=today:
                due.append(key)
        removed=sum(_purge(c,scope,key,"retention_expired") for key in due[:body["limit"]])
        return {"schema":SCHEMA,"expired_sources":min(len(due),body["limit"]),
            "removed_candidate_rows":removed,"more":len(due)>body["limit"],
            "physical_erasure_verified":False}


def inventory(store,scope,after="",limit=50):
    scope.require("view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_semantic_limit")
    if after:
        opaque(after)
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        states={}
        reasons={}
        integrity_holds=0
        expected_current_units=0
        for key in scope.sources:
            try:
                source=_source(c,scope,key)
            except PermissionError:
                state,reason="held","grant_changed"
            else:
                if source is None:
                    state,reason="not_submitted","not_submitted"
                elif today>=source["retain_until"] and source["disposition"]!="deleted":
                    state,reason="expired","retention_expired"
                else:
                    state,reason=source["disposition"],source["reason"]
                    if _current(source,today):
                        expected_current_units+=c.execute("""SELECT COUNT(*) FROM technical_semantic_candidate
                            WHERE project=? AND principal=? AND source_id=? AND source_revision=?""",
                            (scope.project,scope.principal,*key)).fetchone()[0]
                        if type(source["raw"]) is not bytes or _sha(source["raw"])!=source["source_sha256"]:
                            state,reason="held","source_integrity_hold"
                            integrity_holds+=1
            states[state]=states.get(state,0)+1
            reasons[reason]=reasons.get(reason,0)+1
        candidates=[]
        facts={}
        counts={}
        eligible=accepted=0
        extracted=0
        for key,source,row in _rows(c,scope,today):
            extracted+=1
            conflict=_conflict(c,scope,row,today)
            state="held" if conflict and row["status"]!="declined" else row["status"]
            counts[state]=counts.get(state,0)+1
            if not conflict:
                eligible+=1
            public={**_public(key,row),"conflict_hold":conflict,"source_sha256":source["source_sha256"]}
            candidates.append(public)
            if row["status"]=="accepted" and not conflict:
                accepted+=1
                facts.setdefault(row["content_id"],[]).append(public)
        candidates.sort(key=lambda x:x["candidate_id"])
        page=[r for r in candidates if r["candidate_id"]>after]
        # Accepted facts are grouped by exact scoped content; distinct source
        # occurrences remain separately counted in the funnel.
        return {"schema":SCHEMA,"source_states":states,"source_reasons":reasons,"candidate_states":counts,
            "granted_sources":len(scope.sources),"supported_extracted_units":extracted,
            "source_integrity_holds":integrity_holds,"candidate_integrity_holds":max(0,expected_current_units-extracted),
            "eligible_source_units":eligible,"accepted_eligible_units":accepted,
            "accepted_unique_records":len(facts),"retrievable_unique_records":len(facts),
            "unique_yield":len(facts)/eligible if eligible else None,
            "reviewed_unit_conversion_rate":accepted/eligible if eligible else None,
            "automatic_accepted":0,"automatic_yield":0 if eligible else None,
            "items":page[:limit],"next":page[limit-1]["candidate_id"] if len(page)>limit else None,
            "read_only":True,"legacy_or_native_count":None}


def accepted_page(store,scope,after="",limit=50):
    """Canonical exact-content projection, not a native Memory Fabric index."""
    scope.require("view")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_semantic_limit")
    if after:
        opaque(after)
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        facts={}
        for key,source,row in _rows(c,scope,today):
            if row["status"]!="accepted" or _conflict(c,scope,row,today):
                continue
            public=_public(key,row)
            item=facts.setdefault(row["content_id"],{"content_id":row["content_id"],"subject":public["subject"],
                "property":public["property"],"value":public["value"],"provenance":[],"truth_confidence":None})
            item["provenance"].append({k:public[k] for k in ("candidate_id","source_id","source_revision",
                "start_byte","end_byte","span_sha256","transformation","revision","extraction_quality")})
            item["provenance"][-1]["source_sha256"]=source["source_sha256"]
        ids=[k for k in sorted(facts) if k>after]
        return {"schema":SCHEMA,"items":[facts[k] for k in ids[:limit]],
            "next":ids[limit-1] if len(ids)>limit else None,"visible_unique_records":len(facts),
            "current_scope_enforced":True,"native_index_used":False}


INDEX_CONFIG="technical-exact-subject-property-v1"
MAX_BATCH=10
MAX_RETRIES=3


def _scope_digest(scope):
    return digest([scope.project,scope.principal,sorted((list(k),v) for k,v in scope.sources.items())])


def _index_rows(c,scope,today):
    return sorted((r["candidate_id"],r["revision"],r["content_id"],r["subject_id"],r["property"])
        for _,_,r in _rows(c,scope,today) if r["status"]=="accepted" and not _conflict(c,scope,r,today))


def _index_plan(c,scope,today):
    rows=_index_rows(c,scope,today)
    sd=_scope_digest(scope)
    token=digest([INDEX_CONFIG,CONFIG,sd,rows])
    return sd,token,rows


def index_preview(store,scope):
    scope.require("index")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        sd,token,rows=_index_plan(c,scope,stamp()[:10])
        return {"schema":SCHEMA,"preview_token":token,"candidate_count":len(rows),
            "unique_count":len({r[2] for r in rows}),"index_config":INDEX_CONFIG,
            "external_embedding":False,"read_only":True}


def index_commit(store,scope,body):
    scope.require("index")
    fields(body,{"preview_token","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        sd,token,rows=_index_plan(c,scope,stamp()[:10])
        if opaque(body["preview_token"])!=token:
            raise ValueError("semantic_index_preview_changed")
        args=(scope.project,scope.principal,sd)
        c.execute("DELETE FROM technical_semantic_index_entry WHERE project=? AND principal=? AND scope_digest=?",args)
        c.executemany("INSERT INTO technical_semantic_index_entry VALUES(?,?,?,?,?,?,?,?,?)",
            [(*args,token,*r) for r in rows])
        c.execute("""INSERT INTO technical_semantic_index_generation VALUES(?,?,?,?,?,?)
            ON CONFLICT(project,principal,scope_digest) DO UPDATE SET generation=excluded.generation,
            config=excluded.config,created_at=excluded.created_at""",(*args,token,INDEX_CONFIG,stamp()))
        return {"schema":SCHEMA,"generation":token,"candidate_count":len(rows),
            "external_embedding":False,"index_config":INDEX_CONFIG}


def search(store,scope,subject,prop,limit=50):
    scope.require("view")
    subject=opaque(subject)
    if prop not in PROPERTIES or type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_semantic_search")
    today=stamp()[:10]
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        sd,token,rows=_index_plan(c,scope,today)
        args=(scope.project,scope.principal,sd)
        generation=c.execute("SELECT generation,config FROM technical_semantic_index_generation WHERE project=? AND principal=? AND scope_digest=?",args).fetchone()
        use_index=bool(generation and tuple(generation)==(token,INDEX_CONFIG))
        expected={r[0] for r in rows if r[3:]==(subject,prop)}
        if use_index:
            indexed={r[0] for r in c.execute("""SELECT candidate_id FROM technical_semantic_index_entry
                WHERE project=? AND principal=? AND scope_digest=? AND generation=? AND subject_id=? AND property=?""",
                (*args,token,subject,prop))}
            use_index=indexed==expected
        # The index is advisory, not authority. A stale or corrupted index
        # falls back to the current independently verified canonical snapshot.
        items={}
        for key,source,row in _rows(c,scope,today):
            if row["candidate_id"] not in expected:
                continue
            public=_public(key,row)
            item=items.setdefault(row["content_id"],{"content_id":row["content_id"],"subject":subject,
                "property":prop,"value":public["value"],"provenance":[]})
            item["provenance"].append(public)
        return {"schema":SCHEMA,"items":[items[k] for k in sorted(items)[:limit]],
            "visible_unique_records":len(items),"index_current":use_index,
            "external_embedding":False,"current_scope_enforced":True}


def reprocess_preview(store,scope,body):
    scope.require("stage")
    fields(body,KEY_FIELDS|{"content_base64"})
    key=_key(body)
    grant=_grant(scope,key)
    encoded=body["content_base64"]
    if not isinstance(encoded,str) or len(encoded)>((MAX_BYTES+2)//3)*4:
        raise ValueError("source_size_limit")
    raw=base64.b64decode(encoded,validate=True)
    if _sha(raw)!=grant["sha256"] or stamp()[:10]>=grant["retain_until"]:
        raise PermissionError("semantic_source_not_authorized")
    try:
        units,_=extract(raw,grant)
    except Abstain as exc:
        return {"schema":SCHEMA,"held":True,"reason":str(exc),"read_only":True}
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        known={r["content_id"] for _,_,r in _rows(c,scope,stamp()[:10])}
        ids={_content_id(scope,u) for u in units}
        stale=0
        prior=grant["supersedes_revision"]
        if prior:
            old=_source(c,scope,(key[0],prior))
            if old and old["disposition"]=="staged":
                stale=sum(1 for k,_,_ in _rows(c,scope,stamp()[:10]) if k==(key[0],prior))
        return {"schema":SCHEMA,"held":False,"units":len(units),"new_unique":len(ids-known),
            "duplicate_unique":len(ids&known),"prior_units_to_invalidate":stale,"config":CONFIG,"read_only":True}


def batch_stage(store,scope,body):
    """Explicit bounded submission, round-robin by permitted source class.
    No unattended worker; caller retains source bytes and retries explicitly.
    """
    scope.require("stage")
    fields(body,{"items","confirm"})
    if body["confirm"] is not True or not isinstance(body["items"],list) or not 1<=len(body["items"])<=MAX_BATCH:
        raise ValueError("invalid_semantic_batch")
    groups={}
    seen=set()
    for item in body["items"]:
        fields(item,KEY_FIELDS|{"content_base64"})
        key=_key(item)
        grant=_grant(scope,key)
        if key in seen:
            raise ValueError("duplicate_batch_source")
        seen.add(key)
        groups.setdefault(grant["source_class"],[]).append(item)
    results=[]
    while any(groups.values()):
        for kind in sorted(groups):
            if not groups[kind]:
                continue
            item=groups[kind].pop(0)
            key=_key(item)
            grant=_grant(scope,key)
            args=(scope.project,scope.principal,*key,digest(grant))
            try:
                with closing(store.connect()) as c,c:
                    c.execute("BEGIN IMMEDIATE")
                    row=c.execute("""SELECT attempts,state FROM technical_semantic_attempt
                        WHERE project=? AND principal=? AND source_id=? AND source_revision=? AND grant_digest=?""",args).fetchone()
                    attempts=row["attempts"] if row else 0
                    if attempts>=MAX_RETRIES and row["state"]=="retryable":
                        results.append({**dict(zip(("source_id","source_revision"),key)),"state":"held","reason":"retry_budget_exhausted"})
                        continue
                try:
                    outcome=stage(store,scope,{**item,"confirm":True})
                    state,reason="completed",outcome["reason"]
                except sqlite3.OperationalError as exc:
                    if getattr(exc,"sqlite_errorcode",0)&255 not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
                        raise
                    state,reason="retryable","database_busy"
                except (ValueError,PermissionError):
                    state,reason="held","source_request_rejected"
                with closing(store.connect()) as c,c:
                    c.execute("BEGIN IMMEDIATE")
                    c.execute("""INSERT INTO technical_semantic_attempt VALUES(?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(project,principal,source_id,source_revision,grant_digest) DO UPDATE SET
                        attempts=technical_semantic_attempt.attempts+excluded.attempts,state=excluded.state,
                        reason=excluded.reason,changed_at=excluded.changed_at""",
                        (*args,int(state=="retryable"),state,reason,stamp()))
                results.append({"source_id":key[0],"source_revision":key[1],"state":state,"reason":reason})
            except sqlite3.Error:
                results.append({"source_id":key[0],"source_revision":key[1],"state":"unavailable",
                    "reason":"attempt_storage_unavailable"})
    return {"schema":SCHEMA,"items":results,"external_transfer":False,"automatic_acceptance":False}


def diagnostics(store,scope):
    scope.require("view")
    result=inventory(store,scope,limit=1)
    counts={}
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        for key,grant in scope.sources.items():
            row=c.execute("""SELECT state,reason,attempts FROM technical_semantic_attempt WHERE project=? AND principal=?
                AND source_id=? AND source_revision=? AND grant_digest=?""",(scope.project,scope.principal,*key,digest(grant))).fetchone()
            if row:
                reason="retry_budget_exhausted" if row["state"]=="retryable" and row["attempts"]>=MAX_RETRIES else row["reason"]
                counts[reason]=counts.get(reason,0)+1
    result.pop("items",None)
    result.pop("next",None)
    return {**result,"attempt_reasons":counts,"external_embedding":"disabled","worker":"explicit_batch_only"}
