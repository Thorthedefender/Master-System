"""Explicit technical graph declarations. No people, free text or inference.

Registry and source grants are provisioned by an authorized operator. A grant
is an attestation about documentary permission, not independent proof.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import hmac
import json
import os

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
        COMMIT;
    """)


@dataclass(frozen=True)
class TechnicalScope:
    project: str
    principal: str
    actions: frozenset
    endpoints: dict
    declarations: dict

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
        if not isinstance(actions,list) or any(x not in {"declare","view_ontology"} for x in actions):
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
            fields(d,{"source_id","occurrence_id","source_revision","permission_ref","predicate","from_id","to_id"})
            key=tuple(opaque(d[k]) for k in ("source_id","occurrence_id","source_revision"))
            if key in declarations:
                raise ValueError()
            pair=canonical_pair(endpoints,d["predicate"],d["from_id"],d["to_id"])
            declarations[key]=(pair,digest(opaque(d["permission_ref"])))
        return TechnicalScope(project,principal,frozenset(actions),endpoints,declarations)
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


def declare(store,scope,body):
    scope.require("declare")
    fields(body,{"source_id","occurrence_id","source_revision","predicate","from_id","to_id","confirm"})
    if body["confirm"] is not True:
        raise ValueError("confirmation_required")
    key=tuple(opaque(body[k]) for k in ("source_id","occurrence_id","source_revision"))
    pair=canonical_pair(scope.endpoints,body["predicate"],body["from_id"],body["to_id"])
    authorized=scope.declarations.get(key)
    if authorized is None or authorized[0]!=pair:
        raise PermissionError("declaration_not_authorized")
    predicate,from_id,fk,to_id,tk=pair
    permission_digest=authorized[1]
    edge_id="tech-"+digest([scope.project,scope.principal,ONTOLOGY,*pair])
    declaration_digest=digest([ONTOLOGY,*key,*pair,permission_digest])
    now=stamp()
    with closing(store.connect()) as c,c:
        c.execute("BEGIN IMMEDIATE")
        previous=c.execute("""SELECT edge_id,declaration_digest FROM technical_relationship_occurrence
            WHERE project=? AND principal=? AND source_id=? AND occurrence_id=? AND source_revision=?""",
            (scope.project,scope.principal,*key)).fetchone()
        if previous:
            if previous[0]!=edge_id or previous[1]!=declaration_digest:
                raise ValueError("declaration_conflict_requires_review")
            return {"schema":SCHEMA,"ontology":ONTOLOGY,"edge_id":edge_id,
                "edge_created":False,"occurrence_created":False,"idempotent_replay":True,
                "inference_performed":False}
        existing=c.execute("""SELECT from_kind,to_kind,edge_id FROM technical_relationship_edge WHERE
            project=? AND principal=? AND ontology=? AND predicate=? AND from_id=? AND to_id=?""",
            (scope.project,scope.principal,ONTOLOGY,predicate,from_id,to_id)).fetchone()
        if existing and (existing[0]!=fk or existing[1]!=tk or existing[2]!=edge_id):
            raise ValueError("endpoint_type_revision_conflict")
        if not existing:
            c.execute("INSERT INTO technical_relationship_edge VALUES(?,?,?,?,?,?,?,?,?,?)",
                (edge_id,scope.project,scope.principal,ONTOLOGY,predicate,from_id,fk,to_id,tk,now))
        c.execute("INSERT INTO technical_relationship_occurrence VALUES(?,?,?,?,?,?,?,?,?)",
            (scope.project,scope.principal,*key,edge_id,permission_digest,declaration_digest,now))
        return {"schema":SCHEMA,"ontology":ONTOLOGY,"edge_id":edge_id,"edge_created":not bool(existing),
            "occurrence_created":True,"idempotent_replay":False,"inference_performed":False}
