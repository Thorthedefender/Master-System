"""PR37-028: explicit project-scoped component inspection and review notes.

Separate opt-in grants, default denied. No legacy shared state fallback, no
component activation, no cross-project lookup or global cache. Existing owner
registry remains a separate privileged interface, not a tenant-scoped store.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
import re
import sqlite3

from services.identity.msc_identity_enrollment import opaque, stamp
from services.system.msc_project_principal import bind_authorized_scope, current_principal, delegated_action
from services.projects import msc_project_operation_lineage as lineage
from urllib.parse import urlsplit, parse_qs

SCHEMA = "MSC-PROJECT-NAMESPACE-1.0"
PREFIX = "/api/projects/scoped/"
ACTIONS = frozenset({"read_component", "annotate_component"})
_HEX = re.compile(r"[a-f0-9]{64}\Z")


class NamespaceConflict(RuntimeError):
    pass


@dataclass(frozen=True)
class Scope:
    project: str
    principal: str
    actions: frozenset

    def require(self, action):
        if action not in self.actions:
            raise PermissionError("project_scope_denied")


def _strict_pairs(items):
    values={}
    for key,value in items:
        if key in values:
            raise ValueError("duplicate_grant_field")
        values[key]=value
    return values


def _reject_constant(_):
    raise ValueError("invalid_grant_constant")


def authorize(header, project, *, environ=None):
    try:
        project = opaque(project)
        if not isinstance(header, str) or not header.startswith("Bearer ") or not 32 <= len(header[7:]) <= 4096:
            raise ValueError()
        env = os.environ if environ is None else environ
        raw = env.get("MSC_PROJECT_NAMESPACE_GRANTS", "[]")
        if type(raw) is not str or len(raw) > 262144:
            raise ValueError()
        grants = json.loads(raw,object_pairs_hook=_strict_pairs,parse_constant=_reject_constant)
        if type(grants) is not list or len(grants) > 1000:
            raise ValueError()
        token = hashlib.sha256(header[7:].encode()).hexdigest()
        matches = []
        for grant in grants:
            if type(grant) is not dict or set(grant) != {"project","principal","token_sha256","actions"}:
                raise ValueError()
            grant_project, principal = opaque(grant["project"]), opaque(grant["principal"])
            hashed, actions = grant["token_sha256"], grant["actions"]
            if type(hashed) is not str or not _HEX.fullmatch(hashed) or type(actions) is not list:
                raise ValueError()
            if any(type(action) is not str or action not in ACTIONS for action in actions):
                raise ValueError()
            if grant_project == project and hmac.compare_digest(hashed, token):
                matches.append(Scope(project, principal, frozenset(actions)))
        if len(matches) != 1:
            raise ValueError()
        return matches[0]
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError):
        raise PermissionError("project_scope_denied") from None


def install(con):
    con.execute("""CREATE TABLE IF NOT EXISTS project_component_review_notes (
        project_id TEXT NOT NULL, component_id TEXT NOT NULL,
        revision INTEGER NOT NULL CHECK(revision>0), note TEXT NOT NULL,
        principal TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY(project_id,component_id),
        FOREIGN KEY(project_id,component_id)
          REFERENCES project_component_bindings(project_id,component_id) ON DELETE CASCADE)""")
    lineage.install(con)


def _row(con, project, component):
    return con.execute("""SELECT b.project_id,b.component_id,b.title,b.binding_kind,
        b.source_status,b.owner_review_required,n.revision,n.note,n.principal,n.updated_at
        FROM project_component_bindings b
        LEFT JOIN project_component_review_notes n
          ON n.project_id=b.project_id AND n.component_id=b.component_id
        WHERE b.project_id=? AND b.component_id=?""", (project,component)).fetchone()


def _receipt(row):
    if row is None:
        raise KeyError("project_component_not_found")
    item = dict(row)
    item["revision"] = item["revision"] or 0
    item["owner_review_required"] = bool(item["owner_review_required"])
    return {"schema":SCHEMA,"component":item,"activation_performed":False,
            "legacy_state_isolated":False,"grants_authority":False}


def read_component(registry, header, project, component, *, environ=None):
    scope = authorize(header, project, environ=environ)
    with bind_authorized_scope(scope,"read_component"), delegated_action("read_component"):
        return _read_component(registry,component)


def _read_component(registry,component):
    context = current_principal("read_component")
    component = opaque(component)
    # No writable connection or cached data used on the scoped read path.
    with closing(sqlite3.connect(registry.db_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as con:
        con.row_factory = sqlite3.Row
        return {**_receipt(_row(con,context.project,component)),
                'principal_context':context.receipt()}


def annotate_component(registry, header, project, component, body, *, environ=None):
    scope = authorize(header,project,environ=environ)
    with bind_authorized_scope(scope,"annotate_component"), delegated_action("annotate_component"):
        return _annotate_component(registry,component,body)


def _annotate_component(registry,component,body):
    context = current_principal("annotate_component")
    component = opaque(component)
    if type(body) is not dict or not {"expected_revision","note"} <= set(body) or set(body)-{"expected_revision","note","request_key"}:
        raise ValueError("invalid_project_annotation")
    expected, note = body["expected_revision"],body["note"]
    if (type(expected) is not int or not 0 <= expected < 9223372036854775807
            or type(note) is not str or not note.strip() or len(note)>2000 or "\x00" in note):
        raise ValueError("invalid_project_annotation")
    key = opaque(body["request_key"]) if "request_key" in body else None
    digest = lineage.request_digest(expected,note)
    with closing(registry.connect()) as con, con:
        con.execute("BEGIN IMMEDIATE")
        prior = lineage.find_retry(con,context,component,key,digest)
        if prior is not None:
            return prior
        row = _row(con,context.project,component)
        if row is None:
            raise KeyError("project_component_not_found")
        if (row["revision"] or 0) != expected:
            raise NamespaceConflict("project_annotation_revision_changed")
        con.execute("""INSERT INTO project_component_review_notes
            (project_id,component_id,revision,note,principal,updated_at) VALUES(?,?,?,?,?,?)
            ON CONFLICT(project_id,component_id) DO UPDATE SET
            revision=excluded.revision,note=excluded.note,principal=excluded.principal,
            updated_at=excluded.updated_at""",
            (context.project,component,expected+1,note,context.principal,stamp()))
        # Mutation-only grants do not implicitly grant read access.
        receipt = {"schema":SCHEMA,"project_id":context.project,"component_id":component,
                "revision":expected+1,"annotation_recorded":True,
                "principal_context":context.receipt(),
                "lineage":lineage.lineage_receipt(context,component,expected+1),
                "replayed":False,"activation_performed":False,"grants_authority":False}
        lineage.record(con,context,component,key,digest,expected+1,receipt)
        return receipt


def read_lineage(registry,header,project,component,*,after=0,limit=50,environ=None):
    scope = authorize(header,project,environ=environ)
    with bind_authorized_scope(scope,"read_component"), delegated_action("read_component"):
        context = current_principal("read_component")
        component = opaque(component)
        with closing(sqlite3.connect(registry.db_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as con, con:
            con.row_factory = sqlite3.Row
            con.execute("BEGIN")
            if _row(con,context.project,component) is None:
                raise KeyError("project_component_not_found")
            return lineage.page(con,context,component,after=after,limit=limit)


def scoped_http(handler, registry, route, method):
    # Exact identifiers only; never decode a path into additional segments.
    if type(route) is not str or not route.startswith(PREFIX) or len(route)>512:
        return handler.json(404,{"ok":False,"error":"project_scope_route_not_found"})
    parts = route[len(PREFIX):].split("/")
    trace_route = len(parts)==4 and parts[3]=="lineage" and method=="GET"
    if (len(parts)!=3 and not trace_route) or parts[1]!="components":
        return handler.json(404,{"ok":False,"error":"project_scope_route_not_found"})
    project, _, component = parts[:3]
    try:
        if hasattr(handler.headers,"get_all"):
            values=handler.headers.get_all("Authorization",[])
            if len(values)!=1:
                raise PermissionError("project_scope_denied")
            header=values[0]
        else:
            header=handler.headers.get("Authorization")
        if trace_route:
            query = parse_qs(urlsplit(handler.path).query,keep_blank_values=True)
            if set(query)-{"after","limit"} or any(len(v)!=1 for v in query.values()):
                raise ValueError("invalid_lineage_page")
            result = read_lineage(registry,header,project,component,after=int(query.get("after",["0"])[0]),limit=int(query.get("limit",["50"])[0]))
        elif method=="GET":
            result = read_component(registry,header,project,component)
        elif method=="POST":
            # Authorize before accepting body and recheck inside mutation.
            scope = authorize(header,project)
            with bind_authorized_scope(scope,"annotate_component"):
                result = annotate_component(registry,header,project,component,handler._body_json())
        else:
            return handler.json(405,{"ok":False,"error":"method_not_allowed"})
        return handler.json(200,{"ok":True,**result})
    except PermissionError:
        handler.close_connection = True
        return handler.json(403,{"ok":False,"error":"project_scope_denied"})
    except KeyError:
        return handler.json(404,{"ok":False,"error":"project_component_not_found"})
    except lineage.RetryConflict:
        return handler.json(409,{"ok":False,"error":"annotation_idempotency_conflict"})
    except NamespaceConflict:
        return handler.json(409,{"ok":False,"error":"project_annotation_revision_changed"})
    except (ValueError,TypeError):
        handler.close_connection = True
        return handler.json(400,{"ok":False,"error":"invalid_project_scope_request"})
    except sqlite3.Error:
        return handler.json(503,{"ok":False,"error":"project_scope_unavailable"})
