"""Explicit technical graph declarations. No people, free text or inference.

Registry and source grants are provisioned by an authorized operator. A grant
is an attestation about documentary permission, not independent proof.
"""
from contextlib import closing
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import os
from datetime import date

from .msc_identity_enrollment import opaque, fields, digest, stamp

SCHEMA="MSC-TECHNICAL-RELATIONSHIP-1.0"
ONTOLOGY="MSC-TECHNICAL-ONTOLOGY-1.0"
KINDS=frozenset({"project","artifact","document","file","package","service"})
# Strict type pairs; no human roles, private-state predicates or trait fields.
RULES={
    "contains":("directed",frozenset({("project",x) for x in KINDS if x!="project"})),
    "references":("directed",frozenset({("document","document"),("document","artifact"),("artifact","document")})),
    "derived_from":("directed",frozenset({("artifact","artifact"),("artifact","file"),("file","file")})),
    "depends_on":("directed",frozenset({("package","package"),("service","service"),("file","file")})),
    "attached_to":("directed",frozenset({("artifact","artifact"),("file","artifact"),("document","artifact")})),
    "equivalent_version":("symmetric",frozenset({(x,x) for x in ("artifact","file","package","document")})),
}


def install(conn):
    conn.executescript("""
        BEGIN IMMEDIATE;
        CREATE TABLE IF NOT EXISTS technical_relationship_edge(
            edge_id TEXT PRIMARY KEY,
            project TEXT NOT NULL, principal TEXT NOT NULL, ontology TEXT NOT NULL,
            predicate TEXT NOT NULL, from_id TEXT NOT NULL, from_kind TEXT NOT NULL,
            to_id TEXT NOT NULL, to_kind TEXT NOT NULL, created_at TEXT NOT NULL,
            UNIQUE(project,principal,ontology,predicate,from_id,to_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_edge_scope
            ON technical_relationship_edge(project,principal,edge_id);
        CREATE TABLE IF NOT EXISTS technical_relationship_occurrence(
            project TEXT NOT NULL, principal TEXT NOT NULL,
            source_id TEXT NOT NULL, occurrence_id TEXT NOT NULL, source_revision TEXT NOT NULL,
            edge_id TEXT NOT NULL, permission_digest TEXT NOT NULL,
            declaration_digest TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,occurrence_id,source_revision),
            FOREIGN KEY(edge_id) REFERENCES technical_relationship_edge(edge_id)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_occurrence_edge
            ON technical_relationship_occurrence(edge_id);
        CREATE TABLE IF NOT EXISTS technical_relationship_assertion(
            project TEXT NOT NULL, principal TEXT NOT NULL,
            source_id TEXT NOT NULL, occurrence_id TEXT NOT NULL, source_revision TEXT NOT NULL,
            assertion_id TEXT NOT NULL UNIQUE, edge_id TEXT,
            pair_json TEXT NOT NULL, permission_digest TEXT NOT NULL, assertion_digest TEXT NOT NULL,
            polarity TEXT NOT NULL, valid_from TEXT, valid_to TEXT, retain_until TEXT,
            supersedes_revision TEXT, status TEXT NOT NULL, reason TEXT NOT NULL,
            created_at TEXT NOT NULL, changed_at TEXT NOT NULL,
            PRIMARY KEY(project,principal,source_id,occurrence_id,source_revision)
        );
        CREATE INDEX IF NOT EXISTS idx_technical_assertion_edge
            ON technical_relationship_assertion(project,principal,edge_id,status);
        CREATE TABLE IF NOT EXISTS technical_relationship_event(
            event_id TEXT PRIMARY KEY, assertion_id TEXT NOT NULL, action TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(assertion_id) REFERENCES technical_relationship_assertion(assertion_id)
        );
        COMMIT;
    """)


@dataclass(frozen=True)
class TechnicalScope:
    project: str
    principal: str
    actions: frozenset
    endpoints: dict
    declarations: dict
    memory_grants: dict = field(default_factory=dict)

    def require(self,action):
        if action not in self.actions:
            raise PermissionError("technical_action_denied")


def canonical_pair(endpoints,predicate,from_id,to_id):
    if not isinstance(predicate,str) or predicate not in RULES:
        raise ValueError("unsupported_technical_predicate")
    from_id,to_id=opaque(from_id),opaque(to_id)
    if from_id not in endpoints or to_id not in endpoints:
        raise PermissionError("endpoint_not_authorized")
    fk,tk=endpoints[from_id],endpoints[to_id]
    direction,pairs=RULES[predicate]
    if fk not in KINDS or tk not in KINDS or (fk,tk) not in pairs:
        raise ValueError("incompatible_endpoint_types")
    if from_id==to_id:
        raise ValueError("self_edge_not_supported")
    if direction=="symmetric" and to_id<from_id:
        from_id,to_id=to_id,from_id
        fk,tk=tk,fk
    return (predicate,from_id,fk,to_id,tk)


def authorize_technical(header,project):
    project=opaque(project)
    if not isinstance(header,str) or not header.startswith("Bearer ") or not 32<=len(header[7:])<=4096:
        raise PermissionError("technical_auth_required")
    token_hash=hashlib.sha256(header[7:].encode()).hexdigest()
    try:
        grants=json.loads(os.getenv("MSC_TECHNICAL_RELATIONSHIP_GRANTS","[]"))
        if not isinstance(grants,list) or len(grants)>100:
            raise ValueError()
        matches=[g for g in grants if isinstance(g,dict) and isinstance(g.get("token_sha256"),str)
            and hmac.compare_digest(token_hash,g["token_sha256"]) and g.get("project")==project]
        if len(matches)!=1:
            raise PermissionError("technical_auth_required")
        g=matches[0]
        principal=opaque(g["principal"])
        actions=g["actions"]
        if not isinstance(actions,list) or any(x not in {"declare","view_ontology","view_graph","withdraw","delete","memory_intake","memory_review","memory_view","memory_remove","memory_dispatch"} for x in actions):
            raise ValueError()
        endpoints={}
        if not isinstance(g["endpoints"],list) or len(g["endpoints"])>1000:
            raise ValueError()
        for e in g["endpoints"]:
            fields(e,{"endpoint_id","kind"})
            ident=opaque(e["endpoint_id"])
            if ident in endpoints or e["kind"] not in KINDS:
                raise ValueError()
            endpoints[ident]=e["kind"]
        declarations={}
        if not isinstance(g["declarations"],list) or len(g["declarations"])>1000:
            raise ValueError()
        for d in g["declarations"]:
            fields(d,{"source_id","occurrence_id","source_revision","permission_ref","predicate","from_id","to_id"},OPTIONS)
            key=tuple(opaque(d[k]) for k in ("source_id","occurrence_id","source_revision"))
            if key in declarations:
                raise ValueError()
            pair=declared_pair(endpoints,d)
            options=assertion_options(d)
            if options["supersedes_revision"]==key[2]:
                raise ValueError("self_supersession")
            declarations[key]=(pair,digest(opaque(d["permission_ref"])),options)
        memory_grants={}
        items=g.get("memory_grants",[])
        if not isinstance(items,list) or len(items)>1000:
            raise ValueError("invalid_memory_grants")
        for m in items:
            fields(m,{"source_id","occurrence_id","source_revision","destination","permission_ref"})
            key=tuple(opaque(m[k]) for k in ("source_id","occurrence_id","source_revision"))
            if key not in declarations or key in memory_grants:
                raise ValueError("invalid_memory_grant")
            memory_grants[key]=(opaque(m["destination"]),digest(opaque(m["permission_ref"])))
        return TechnicalScope(project,principal,frozenset(actions),endpoints,declarations,memory_grants)
    except PermissionError:
        raise
    except (ValueError,TypeError,KeyError):
        raise PermissionError("technical_grant_invalid") from None


def ontology(scope):
    scope.require("view_ontology")
    return {"schema":SCHEMA,"ontology":ONTOLOGY,"endpoint_kinds":sorted(KINDS),
        "predicates":[{"predicate":p,"direction":d,"allowed_pairs":[list(x) for x in sorted(pairs)]}
                      for p,(d,pairs) in sorted(RULES.items())],
        "person_endpoints_permitted":False,"inference_permitted":False}


# Explicit versioned lifecycle; legacy occurrence rows are never silently promoted.
OPTIONS={"polarity","valid_from","valid_to","retain_until","supersedes_revision","hold"}
DECLARATION_FIELDS={"source_id","occurrence_id","source_revision","predicate","from_id","to_id"}


def day(value):
    if value is None:
        return None
    if not isinstance(value,str) or len(value)!=10 or date.fromisoformat(value).isoformat()!=value:
        raise ValueError("invalid_validity_date")
    return value


def assertion_options(body):
    result={"polarity":body.get("polarity","positive"),"valid_from":day(body.get("valid_from")),
        "valid_to":day(body.get("valid_to")),"retain_until":day(body.get("retain_until")),
        "supersedes_revision":body.get("supersedes_revision"),"hold":body.get("hold")}
    if result["polarity"] not in ("positive","negative") or result["hold"] not in (None,"ambiguous_endpoint","unsupported_predicate"):
        raise ValueError("invalid_assertion_options")
    if result["supersedes_revision"] is not None:
        opaque(result["supersedes_revision"])
    if result["valid_from"] and result["valid_to"] and result["valid_from"]>=result["valid_to"]:
        raise ValueError("invalid_validity_interval")
    if result["valid_from"] and result["retain_until"] and result["valid_from"]>=result["retain_until"]:
        raise ValueError("invalid_retention_interval")
    return result


def declared_pair(endpoints,body):
    hold=body.get("hold")
    if hold=="unsupported_predicate":
        predicate=opaque(body["predicate"])
        if predicate in RULES:
            raise ValueError("known_predicate_not_unclassified")
        left,right=opaque(body["from_id"]),opaque(body["to_id"])
        if left not in endpoints or right not in endpoints:
            raise PermissionError("endpoint_not_authorized")
        return ("unclassified",left,endpoints[left],right,endpoints[right],digest(predicate))
    if hold=="ambiguous_endpoint":
        # An exact authorized placeholder is retained as a candidate, not resolved.
        predicate=body["predicate"]
        if not isinstance(predicate,str) or predicate not in RULES:
            raise ValueError("unsupported_technical_predicate")
        left,right=opaque(body["from_id"]),opaque(body["to_id"])
        if left not in endpoints or right not in endpoints:
            raise PermissionError("endpoint_not_authorized")
        return (predicate,left,endpoints[left],right,endpoints[right],"ambiguous")
    return canonical_pair(endpoints,body["predicate"],body["from_id"],body["to_id"])


def assertion_digest(key,pair,permission,options):
    return digest([ONTOLOGY,*key,*pair,permission,options])


def _record(c,scope,key):
    row=c.execute("""SELECT * FROM technical_relationship_assertion WHERE
        project=? AND principal=? AND source_id=? AND occurrence_id=? AND source_revision=?""",
        (scope.project,scope.principal,*key)).fetchone()
    return dict(row) if row else None


def _authorized_row(c,scope,key):
    grant=scope.declarations.get(key)
    row=_record(c,scope,key)
    if grant is None or row is None or row["assertion_digest"]!=assertion_digest(key,*grant):
        return None
    # A corrupted row cannot acquire authority merely by retaining its digest.
    pair,permission,options=grant
    try:
        expected_assertion="assert-"+digest([scope.project,scope.principal,*key])
        if (row["assertion_id"]!=expected_assertion or tuple(json.loads(row["pair_json"]))!=pair or row["permission_digest"]!=permission
                or any(row[k]!=options[k] for k in ("polarity","valid_from","valid_to","retain_until","supersedes_revision"))):
            return None
    except (ValueError,TypeError):
        return None
    return row


def _event(c,assertion_id,action,now):
    c.execute("INSERT OR IGNORE INTO technical_relationship_event VALUES(?,?,?,?)",
        (digest([assertion_id,action]),assertion_id,action,now))


def _in_window(row,today):
    return ((not row["valid_from"] or row["valid_from"]<=today) and
        (not row["valid_to"] or today<row["valid_to"]) and
        (not row["retain_until"] or today<row["retain_until"]))


def _effective(row,today):
    return row["status"] in ("active","negative") and _in_window(row,today)


def _visible_rows(c,scope):
    # The current grant set is bounded to 1000 exact source occurrences. No
    # broad historical scan or endpoint-only authorization.
    rows=[]
    for key in sorted(scope.declarations):
        row=_authorized_row(c,scope,key)
        if row is not None:
            rows.append(row)
    return rows


def declare(store,scope,body,*,expected_prior=None):
    scope.require("declare")
    fields(body,DECLARATION_FIELDS|{"confirm"},OPTIONS)
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))
    pair=declared_pair(scope.endpoints,body)
    options=assertion_options(body)
    authorized=scope.declarations.get(key)
    if authorized is None or authorized[0]!=pair or authorized[2]!=options:
        raise PermissionError("declaration_not_authorized")
    permission=authorized[1]
    fingerprint=assertion_digest(key,pair,permission,options)
    aid="assert-"+digest([scope.project,scope.principal,*key])
    now=stamp()
    today=now[:10]
    positive=options["polarity"]=="positive"
    eligible=options["hold"] is None
    edge_id="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair]) if eligible else None
    # The original occurrence fingerprint is retained for compatible positive declarations.
    old_digest=digest([ONTOLOGY,*key,*pair,permission])
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        previous=_record(c,scope,key)
        if previous:
            if expected_prior is not None and previous["assertion_digest"]!=fingerprint:
                raise ValueError("correction_preview_changed")
            if previous["assertion_digest"]!=fingerprint:
                # Durable conflict marker without storing unauthorized replacement values.
                _event(c,previous["assertion_id"],"conflict_requires_review",now)
                c.execute("UPDATE technical_relationship_assertion SET status='held',reason='revision_conflict',changed_at=? WHERE assertion_id=? AND status IN ('active','negative')",
                    (now,previous["assertion_id"]))
                return {"schema":SCHEMA,"assertion_id":previous["assertion_id"],"status":"held","reason":"revision_conflict",
                    "edge_created":False,"occurrence_created":False,"idempotent_replay":False,"inference_performed":False}
            return {"schema":SCHEMA,"ontology":ONTOLOGY,"assertion_id":aid,"edge_id":previous["edge_id"] if previous["status"]=="active" else None,
                "status":previous["status"],"edge_created":False,"occurrence_created":False,
                "idempotent_replay":True,"inference_performed":False}
        legacy=c.execute("""SELECT edge_id,declaration_digest FROM technical_relationship_occurrence
            WHERE project=? AND principal=? AND source_id=? AND occurrence_id=? AND source_revision=?""",
            (scope.project,scope.principal,*key)).fetchone()
        if legacy:
            return {"schema":SCHEMA,"status":"held","reason":"legacy_provenance_review",
                "edge_created":False,"occurrence_created":False,"idempotent_replay":False,"inference_performed":False}
        supersedes=options["supersedes_revision"]
        prior=None
        if supersedes is not None:
            prior=_authorized_row(c,scope,(key[0],key[1],supersedes))
            if (prior is None or prior["status"] not in ("active","negative","held") or supersedes==key[2]
                    or not positive or not eligible or (options["valid_from"] and options["valid_from"]>today)
                    or (options["valid_to"] and options["valid_to"]<=today)
                    or (options["retain_until"] and options["retain_until"]<=today)):
                raise ValueError("supersession_requires_current_authorized_revision")
        if expected_prior is not None and (prior is None or _correction_fingerprint(scope,prior,key,authorized)!=expected_prior):
            raise ValueError("correction_preview_changed")
        # Unrelated source revisions cannot silently replace previous assertions.
        sibling=c.execute("""SELECT 1 FROM technical_relationship_assertion WHERE project=? AND principal=?
            AND source_id=? AND occurrence_id=? AND status IN ('active','negative','held') LIMIT 1""",
            (scope.project,scope.principal,key[0],key[1])).fetchone()
        status="active" if positive else "negative"
        reason="declared_positive" if positive else "declared_negative"
        if not eligible:
            status,reason="held",options["hold"]
        elif sibling and prior is None:
            status,reason="held","revision_requires_supersession"
        elif options["retain_until"] and options["retain_until"]<=today:
            status,reason="rejected","retention_expired"
        if eligible and status in ("active","negative"):
            opposite="negative" if positive else "positive"
            # Hold conflicting evidence rather than choosing a winner. All retained
            # contradictory current grants are excluded from graph reads.
            # Conflicts are a namespace invariant even across different credentials.
            # Do not disclose the opposing assertion to a narrower credential.
            others=c.execute("""SELECT * FROM technical_relationship_assertion WHERE
                project=? AND principal=? AND edge_id=? AND polarity=?
                AND status IN ('active','negative','held')""",(scope.project,scope.principal,edge_id,opposite))
            for candidate in others:
                other=dict(candidate)
                if ((other["status"] in ("active","negative") or other["reason"]=="contradictory_assertion")
                        and _in_window(other,today) and (prior is None or other["assertion_id"]!=prior["assertion_id"])):
                    status,reason="held","contradictory_assertion"
                    break
        created=False
        if status=="active":
            predicate,left,lk,right,rk=pair
            existing=c.execute("""SELECT from_kind,to_kind,edge_id FROM technical_relationship_edge WHERE
                project=? AND principal=? AND ontology=? AND predicate=? AND from_id=? AND to_id=?""",
                (scope.project,scope.principal,ONTOLOGY,predicate,left,right)).fetchone()
            if existing and tuple(existing)!=(lk,rk,edge_id):
                raise ValueError("endpoint_type_revision_conflict")
            if not existing:
                c.execute("INSERT INTO technical_relationship_edge VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (edge_id,scope.project,scope.principal,ONTOLOGY,predicate,left,lk,right,rk,now))
                created=True
            c.execute("INSERT INTO technical_relationship_occurrence VALUES(?,?,?,?,?,?,?,?,?)",
                (scope.project,scope.principal,*key,edge_id,permission,old_digest,now))
        c.execute("""INSERT INTO technical_relationship_assertion VALUES
            (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (scope.project,scope.principal,*key,aid,edge_id,json.dumps(pair,separators=(",",":")),
             permission,fingerprint,options["polarity"],options["valid_from"],options["valid_to"],options["retain_until"],
             supersedes,status,reason,now,now))
        _event(c,aid,"declare",now)
        if prior is not None and status=="active":
            c.execute("UPDATE technical_relationship_assertion SET status='superseded',reason='explicit_revision',changed_at=? WHERE assertion_id=?",
                (now,prior["assertion_id"]))
            _event(c,prior["assertion_id"],"superseded",now)
        return {"schema":SCHEMA,"ontology":ONTOLOGY,"assertion_id":aid,"edge_id":edge_id if status=="active" else None,
            "status":status,"reason":reason,"edge_created":created,"occurrence_created":status=="active",
            "idempotent_replay":False,"inference_performed":False}


def retire(store,scope,body):
    fields(body,{"source_id","occurrence_id","source_revision","action","confirm"})
    action=body["action"]
    if action not in ("withdraw","delete") or body["confirm"] is not True:
        raise ValueError("invalid_retirement")
    scope.require(action)
    key=tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))
    target="withdrawn" if action=="withdraw" else "deleted"
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        row=_authorized_row(c,scope,key)
        if row is None:
            raise PermissionError("declaration_not_authorized")
        if row["status"] in ("withdrawn","deleted"):
            return {"assertion_id":row["assertion_id"],"status":row["status"],"replay":True}
        now=stamp()
        c.execute("UPDATE technical_relationship_assertion SET status=?,reason=?,changed_at=? WHERE assertion_id=?",
            (target,"explicit_"+action,now,row["assertion_id"]))
        _event(c,row["assertion_id"],action,now)
        return {"assertion_id":row["assertion_id"],"status":target,"replay":False,"physical_erasure":False}


def graph_snapshot(store,scope):
    scope.require("view_graph")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        return _graph_snapshot(c,scope,_visible_rows(c,scope),stamp()[:10])


def _graph_snapshot(c,scope,rows,today):
    # A narrower credential cannot bypass a recorded contradiction.
    # Scope filters still govern all disclosed rows and provenance.
    blocked=set()
    for edge_id in {r["edge_id"] for r in rows if r["status"]=="active"}:
        if c.execute("""SELECT 1 FROM technical_relationship_assertion WHERE project=? AND principal=?
            AND edge_id=? AND polarity='negative' AND (status='negative' OR
            (status='held' AND reason='contradictory_assertion'))
            AND (valid_from IS NULL OR valid_from<=?) AND (valid_to IS NULL OR valid_to>?)
            AND (retain_until IS NULL OR retain_until>?) LIMIT 1""",
            (scope.project,scope.principal,edge_id,today,today,today)).fetchone():
            blocked.add(edge_id)
    groups={}
    for r in rows:
        if r["status"]!="active" or r["polarity"]!="positive" or r["reason"]!="declared_positive" or not _effective(r,today) or r["edge_id"] in blocked:
            continue
        # Conflict existence may hold a narrower scope, but never disclose hidden rows.
        if c.execute("""SELECT 1 FROM technical_relationship_assertion WHERE project=? AND principal=?
            AND source_id=? AND occurrence_id=? AND status='held'
            AND reason IN ('revision_requires_supersession','revision_conflict') LIMIT 1""",
            (scope.project,scope.principal,r["source_id"],r["occurrence_id"])).fetchone():
            continue
        if c.execute("""SELECT 1 FROM technical_relationship_event WHERE assertion_id=?
            AND action IN ('withdraw','delete','superseded','conflict_requires_review') LIMIT 1""",
            (r["assertion_id"],)).fetchone():
            continue
        key=(r["source_id"],r["occurrence_id"],r["source_revision"])
        if scope.declarations[key][2]["hold"] is not None:
            continue
        e=c.execute("""SELECT * FROM technical_relationship_edge WHERE edge_id=? AND project=? AND principal=?""",
            (r["edge_id"],scope.project,scope.principal)).fetchone()
        o=c.execute("""SELECT edge_id,permission_digest,declaration_digest FROM technical_relationship_occurrence WHERE project=? AND principal=?
            AND source_id=? AND occurrence_id=? AND source_revision=?""",
            (scope.project,scope.principal,r["source_id"],r["occurrence_id"],r["source_revision"])).fetchone()
        pair=tuple(json.loads(r["pair_json"]))
        key=(r["source_id"],r["occurrence_id"],r["source_revision"])
        if e is None or o is None or tuple(o)!=(r["edge_id"],r["permission_digest"],digest([ONTOLOGY,*key,*pair,r["permission_digest"]])):
            continue
        edge=dict(e)
        if pair!=(edge["predicate"],edge["from_id"],edge["from_kind"],edge["to_id"],edge["to_kind"]) or edge["ontology"]!=ONTOLOGY:
            continue
        if edge["edge_id"]!="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair]):
            continue
        if scope.endpoints.get(edge["from_id"])!=edge["from_kind"] or scope.endpoints.get(edge["to_id"])!=edge["to_kind"]:
            continue
        item=groups.setdefault(edge["edge_id"],{k:edge[k] for k in ("edge_id","predicate","from_id","from_kind","to_id","to_kind","ontology")})
        item.update(grounding={"status":"accepted_declared_edge","conflict_state":"no_blocking_conflict_observed",
            "uncertainty":"source_declaration_not_independent_fact","scope_checked":True,
            "source_truth_verified":False,"inference_performed":False,"grants_authority":False})
        item.setdefault("provenance",[]).append({**{k:r[k] for k in ("assertion_id","source_id","occurrence_id","source_revision","valid_from","valid_to","retain_until")},
            "assertion_status":"active","polarity":"positive"})
    return [groups[k] for k in sorted(groups)]


def graph_page(store,scope,after="",limit=50):
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_graph_page_limit")
    if after:
        opaque(after)
    rows=[r for r in graph_snapshot(store,scope) if r["edge_id"]>after]
    return {"schema":SCHEMA,"items":rows[:limit],"next":rows[limit-1]["edge_id"] if len(rows)>limit else None,
        "relationship_grounding":"scoped_declared_edges_only","inference_performed":False,
        "complete_graph_verified":False,"grants_authority":False}


def graph_walk(store,scope,start,depth=3,limit=100):
    scope.require("view_graph")
    start=opaque(start)
    if start not in scope.endpoints:
        raise PermissionError("endpoint_not_authorized")
    if type(depth) is not int or not 0<=depth<=8 or type(limit) is not int or not 1<=limit<=200:
        raise ValueError("invalid_traversal_bounds")
    adjacency={}
    for edge in graph_snapshot(store,scope):
        adjacency.setdefault(edge["from_id"],[]).append((edge["to_id"],edge))
        if RULES[edge["predicate"]][0]=="symmetric":
            adjacency.setdefault(edge["to_id"],[]).append((edge["from_id"],edge))
    seen=set()
    emitted=set()
    results=[]
    truncated=False

    def visit(node,path,level):
        nonlocal truncated
        seen.add(node)
        if level>=depth:
            truncated=truncated or any(e["edge_id"] not in emitted for _,e in adjacency.get(node,[]))
            return
        for target,edge in adjacency.get(node,[]):
            if edge["edge_id"] in emitted:
                continue
            if len(results)>=limit:
                truncated=True
                return
            emitted.add(edge["edge_id"])
            cycle=target in path
            results.append({"edge_id":edge["edge_id"],"from_id":node,"to_id":target,"cycle":cycle,
                "revisited":target in seen,"predicate":edge["predicate"],
                "grounding":edge["grounding"],"provenance":edge["provenance"]})
            if not cycle and target not in seen:
                visit(target,(*path,target),level+1)

    visit(start,(start,),0)
    return {"items":results,"truncated":truncated}


def graph_metrics(store,scope):
    scope.require("view_graph")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        rows=_visible_rows(c,scope)
        counts={}
        for row in rows:
            counts[row["status"]]=counts.get(row["status"],0)+1
        today=stamp()[:10]
        visible=_graph_snapshot(c,scope,rows,today)
        valid=sum(len(e["provenance"]) for e in visible)
        # A recorded active assertion can still be blocked by conflict, validity,
        # retention or missing evidence. Keep that distinction observable.
        return {"schema":SCHEMA,"authorized_assertions":len(rows),"states":counts,
            "valid_visible_edges":len(visible),"valid_visible_assertions":valid,
            "unresolved_assertions":counts.get("held",0),
            "active_but_not_visible":counts.get("active",0)-valid,
            "policy_rejected_assertions":counts.get("rejected",0),
            "negative_assertions":counts.get("negative",0),
            "unsubmitted_or_unverified_grants":len(scope.declarations)-len(rows),
            "unauthorized_attempt_count":None,"no_inference":True}


def structured_reference(store,scope,body):
    # Only explicit typed IDs and a fixed manifest shape; no content scraping.
    fields(body,{"schema","source_id","occurrence_id","source_revision","kind","from_id","to_id","confirm"},OPTIONS)
    if body["schema"]!="MSC-TECHNICAL-REFERENCE-1.0":
        raise ValueError("unsupported_reference_schema")
    mappings={"document_citation":("references",{"document"},{"document","artifact"}),
        "project_member":("contains",{"project"},KINDS-{"project"}),
        "build_input":("derived_from",{"artifact","file"},{"artifact","file"}),
        "package_dependency":("depends_on",{"package"},{"package"}),
        "file_dependency":("depends_on",{"file"},{"file"}),
        "service_dependency":("depends_on",{"service"},{"service"}),
        "evidence_attachment":("attached_to",{"artifact","file","document"},{"artifact"})}
    kind=body["kind"]
    if not isinstance(kind,str) or kind not in mappings:
        raise ValueError("unsupported_reference_kind")
    predicate,left_kinds,right_kinds=mappings[kind]
    left,right=opaque(body["from_id"]),opaque(body["to_id"])
    if scope.endpoints.get(left) not in left_kinds or scope.endpoints.get(right) not in right_kinds:
        raise PermissionError("reference_endpoint_not_authorized")
    payload={k:v for k,v in body.items() if k not in ("schema","kind")}
    return declare(store,scope,{**payload,"predicate":predicate})


def _integrity_findings(c,scope,row):
    if row["status"]!="active":
        return []
    reasons=[]
    e=c.execute("""SELECT * FROM technical_relationship_edge WHERE edge_id=? AND project=? AND principal=?""",
        (row["edge_id"],scope.project,scope.principal)).fetchone()
    key=(row["source_id"],row["occurrence_id"],row["source_revision"])
    pair=tuple(json.loads(row["pair_json"]))
    if e is None:
        reasons.append("missing_edge")
    elif pair!=(e["predicate"],e["from_id"],e["from_kind"],e["to_id"],e["to_kind"]) or e["ontology"]!=ONTOLOGY or e["edge_id"]!="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair]):
        reasons.append("edge_contract_mismatch")
    elif scope.endpoints.get(e["from_id"])!=e["from_kind"] or scope.endpoints.get(e["to_id"])!=e["to_kind"]:
        reasons.append("endpoint_registry_mismatch")
    occurrence=c.execute("""SELECT edge_id,permission_digest,declaration_digest FROM technical_relationship_occurrence
        WHERE project=? AND principal=? AND source_id=? AND occurrence_id=? AND source_revision=?""",
        (scope.project,scope.principal,*key)).fetchone()
    if occurrence is None:
        reasons.append("missing_occurrence")
    elif tuple(occurrence)!=(row["edge_id"],row["permission_digest"],digest([ONTOLOGY,*key,*pair,row["permission_digest"]])):
        reasons.append("occurrence_contract_mismatch")
    return reasons


def integrity_scan(store,scope):
    scope.require("view_graph")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        rows=_visible_rows(c,scope)
        findings={}
        affected=0
        unverified=0
        for key in scope.declarations:
            raw=_record(c,scope,key)
            if raw is not None and _authorized_row(c,scope,key) is None:
                unverified+=1
        for row in rows:
            reasons=_integrity_findings(c,scope,row)
            affected+=bool(reasons)
            for reason in reasons:
                findings[reason]=findings.get(reason,0)+1
        return {"schema":SCHEMA,"checked_assertions":len(rows),"affected_assertions":affected,
            "unverified_assertions":unverified,"findings":findings,"read_only":True}


def orphan_preview(store,scope,body):
    scope.require("view_graph")
    scope.require("declare")
    fields(body,{"source_id","occurrence_id","source_revision","replacement_revision"})
    key=tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))
    replacement=(*key[:2],opaque(body["replacement_revision"]))
    grant=scope.declarations.get(replacement)
    if grant is None or grant[2]["supersedes_revision"]!=key[2] or grant[2]["hold"] is not None or grant[2]["polarity"]!="positive":
        raise PermissionError("replacement_not_authorized")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        row=_authorized_row(c,scope,key)
        if row is None:
            raise PermissionError("declaration_not_authorized")
        reasons=_integrity_findings(c,scope,row)
        if not reasons:
            raise ValueError("orphan_not_detected")
        if _record(c,scope,replacement) is not None:
            raise ValueError("replacement_revision_already_recorded")
        pair,permission,options=grant
        return {"schema":SCHEMA,"assertion_id":row["assertion_id"],"findings":reasons,
            "replacement":{"source_revision":replacement[2],"predicate":pair[0],"from_id":pair[1],"to_id":pair[3],
                "declaration_digest":assertion_digest(replacement,pair,permission,options)},
            "read_only":True,"automatic_reassignment":False}


def _correction_fingerprint(scope,prior,key,grant):
    return digest([scope.project,scope.principal,prior["assertion_id"],prior["assertion_digest"],
        prior["status"],prior["changed_at"],list(key),assertion_digest(key,*grant)])


def correction_preview(store,scope,body):
    scope.require("view_graph")
    scope.require("declare")
    fields(body,{"source_id","occurrence_id","source_revision","replacement_revision"})
    key=tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))
    replacement=(*key[:2],opaque(body["replacement_revision"]))
    grant=scope.declarations.get(replacement)
    if grant is None or grant[2]["supersedes_revision"]!=key[2] or grant[2]["hold"] is not None or grant[2]["polarity"]!="positive":
        raise PermissionError("replacement_not_authorized")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        prior=_authorized_row(c,scope,key)
        if prior is None or prior["status"] not in ("active","negative","held"):
            raise PermissionError("current_assertion_not_authorized")
        if _record(c,scope,replacement) is not None:
            raise ValueError("replacement_revision_already_recorded")
        pair,permission,options=grant
        declaration={"source_id":key[0],"occurrence_id":key[1],"source_revision":replacement[2],
            "predicate":pair[0],"from_id":pair[1],"to_id":pair[3],**options}
        return {"schema":SCHEMA,"prior_assertion_id":prior["assertion_id"],"prior_status":prior["status"],
            "replacement":declaration,"preview_token":_correction_fingerprint(scope,prior,replacement,grant),
            "read_only":True}


def correction_commit(store,scope,body):
    scope.require("view_graph")
    scope.require("declare")
    fields(body,{"declaration","preview_token","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    token=opaque(body["preview_token"])
    declaration=body["declaration"]
    fields(declaration,DECLARATION_FIELDS,OPTIONS)
    if not declaration.get("supersedes_revision"):
        raise ValueError("supersession_required")
    return declare(store,scope,{**declaration,"confirm":True},expected_prior=token)


def _legacy_receipts(c,scope):
    # Exact currently granted occurrence only. No full-scope historical graph scan.
    items=[]
    for key,grant in sorted(scope.declarations.items()):
        if _record(c,scope,key) is not None:
            continue
        row=c.execute("""SELECT o.edge_id,o.declaration_digest,o.permission_digest,e.ontology,e.predicate,
            e.from_id,e.from_kind,e.to_id,e.to_kind FROM technical_relationship_occurrence o
            LEFT JOIN technical_relationship_edge e ON e.edge_id=o.edge_id AND e.project=o.project AND e.principal=o.principal
            WHERE o.project=? AND o.principal=? AND o.source_id=? AND o.occurrence_id=? AND o.source_revision=?""",
            (scope.project,scope.principal,*key)).fetchone()
        if row is None:
            continue
        pair,permission,options=grant
        compatible=(row["ontology"]==ONTOLOGY and tuple(row[k] for k in ("predicate","from_id","from_kind","to_id","to_kind"))==pair
            and row["permission_digest"]==permission and row["declaration_digest"]==digest([ONTOLOGY,*key,*pair,permission])
            and row["edge_id"]=="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair]))
        reason=("unknown_legacy_ontology_or_missing_edge" if row["ontology"]!=ONTOLOGY else
            "legacy_receipt_requires_review" if compatible else "legacy_provenance_unverified")
        items.append({"source_id":key[0],"occurrence_id":key[1],"source_revision":key[2],
            "status":"held","reason":reason,"verified_active":False,
            "edge_id":row["edge_id"] if compatible else None})
    return items


def legacy_page(store,scope,after="",limit=50):
    scope.require("view_graph")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_graph_page_limit")
    if after:
        opaque(after)
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        items=[{**r,"cursor":digest([r["source_id"],r["occurrence_id"],r["source_revision"]])}
            for r in _legacy_receipts(c,scope)]
    items=sorted((r for r in items if r["cursor"]>after),key=lambda r:r["cursor"])
    return {"schema":SCHEMA,"items":items[:limit],"next":items[limit-1]["cursor"] if len(items)>limit else None,
        "active_promotion":False}


def audit_export(store,scope):
    scope.require("view_graph")
    with closing(store.connect()) as c,c:
        c.execute("BEGIN")
        rows=_visible_rows(c,scope)
        graph=_graph_snapshot(c,scope,rows,stamp()[:10])
        legacy=_legacy_receipts(c,scope)
        counts={}
        for r in rows:
            counts[r["status"]]=counts.get(r["status"],0)+1
        legacy_counts={}
        for r in legacy:
            legacy_counts[r["reason"]]=legacy_counts.get(r["reason"],0)+1
        integrity={}
        for r in rows:
            for reason in _integrity_findings(c,scope,r):
                integrity[reason]=integrity.get(reason,0)+1
        return {"schema":"MSC-TECHNICAL-AUDIT-1.0","captured_at":stamp(),"active_edges":len(graph),
            "visible_occurrences":sum(len(e["provenance"]) for e in graph),"assertion_states":counts,
            "legacy_held":legacy_counts,"integrity_findings":integrity,
            "scope":"current_grant_only","read_only":True,"contains_endpoint_labels":False}
