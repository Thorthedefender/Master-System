"""Strict HTTP adapter for the consent-scoped enrollment extension."""
import json
import re
import sqlite3
from urllib.parse import parse_qs
from .msc_identity_enrollment import authorize, fields
from .msc_technical_relationships import (authorize_technical, declare, ontology, retire,
    structured_reference, graph_page, graph_walk, graph_metrics, integrity_scan, orphan_preview,
    correction_preview, correction_commit, audit_export, legacy_page)
from services.relational import msc_technical_relational_memory as technical_memory
from services.fabric import msc_technical_semantic_memory as technical_semantic
from services.fabric import msc_technical_learning_review as technical_learning
from services.fabric import msc_technical_event_journal as technical_events
from services.fabric import msc_technical_run_coordinator as technical_runs

PREFIX="/api/identity/enrollment/"
MAX_BODY=256*1024


def _header_values(headers, key):
    # Real HTTPMessage preserves duplicate fields; older fixture dicts do not.
    if hasattr(headers,"get_all"):
        return headers.get_all(key,[])
    value=headers.get(key)
    return [] if value is None else [value]


def _route_guard(handler,route):
    if type(route) is not str or not route.startswith(PREFIX) or len(route)>256:
        raise ValueError("invalid_enrollment_route")
    auth=_header_values(handler.headers,"Authorization")
    if len(auth)!=1 or type(auth[0]) is not str or not auth[0].startswith("Bearer "):
        raise PermissionError("enrollment_scope_denied")


def post(handler,store,route):
    try:
        _route_guard(handler,route)
        if _header_values(handler.headers,"Transfer-Encoding"):
            raise ValueError("unsupported_transfer_encoding")
        lengths=_header_values(handler.headers,"Content-Length")
        if len(lengths)!=1 or type(lengths[0]) is not str or not re.fullmatch(r"[0-9]{1,6}",lengths[0]):
            raise ValueError("invalid_body_size")
        length=int(lengths[0])
        if not 1<=length<=MAX_BODY:
            raise ValueError("invalid_body_size")
        types=_header_values(handler.headers,"Content-Type")
        if len(types)!=1 or types[0].split(";")[0].strip().lower()!="application/json":
            raise ValueError("json_required")
        raw=handler.rfile.read(length)
        if len(raw)!=length:
            raise ValueError("incomplete_body")
        def pairs(items):
            result={}
            for k,v in items:
                if k in result:
                    raise ValueError("duplicate_json_key")
                result[k]=v
            return result
        def invalid_constant(_):
            raise ValueError("nonfinite_json")
        body=json.loads(raw.decode("utf-8"),object_pairs_hook=pairs,parse_constant=invalid_constant)
        if not isinstance(body,dict):
            raise ValueError("invalid_request")
        project=body.pop("project",None)
        action=route[len(PREFIX):]
        if action.startswith("runs/"):
            operations={"runs/plan":technical_runs.plan,"runs/start":technical_runs.start,"runs/tick":technical_runs.tick,
                "runs/control":technical_runs.control,"runs/recover/preview":technical_runs.recover_preview,
                "runs/recover":technical_runs.recover}
            operation=operations.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"run_route_not_found"})
            header=handler.headers.get("Authorization")
            run_scope=technical_runs.authorize(header,project)
            result=operation(store,run_scope,body,header) if action in ("runs/plan","runs/start","runs/tick") else operation(store,run_scope,body)
            return handler.json(200,{"ok":True,"result":result})
        if action.startswith("events/"):
            operations={"events/append":technical_events.append,"events/consume":technical_events.consume,
                "events/batch":technical_events.consume_batch,"events/lease":technical_events.acquire_lease,
                "events/failure":technical_events.report_failure,"events/failure/preview":technical_events.failure_preview,
                "events/failure/release":technical_events.failure_release,"events/loop/preview":technical_events.loop_preview,
                "events/loop/release":technical_events.loop_release,"events/archive/preview":technical_events.archive_preview,
                "events/archive/commit":technical_events.archive_commit,"events/alerts":technical_events.record_alerts}
            operation=operations.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"event_route_not_found"})
            event_scope=technical_events.authorize(handler.headers.get("Authorization"),project)
            return handler.json(200,{"ok":True,"result":operation(store,event_scope,body)})
        if action.startswith("learning/"):
            operations={"learning/submit":technical_learning.submit,"learning/preview":technical_learning.preview,
                "learning/decide":technical_learning.decide,"learning/batch/preview":technical_learning.batch_preview,
                "learning/batch/decide":technical_learning.batch_decide,"learning/rollback/preview":technical_learning.rollback_preview,
                "learning/rollback/commit":technical_learning.rollback_commit,"learning/feedback":technical_learning.feedback,
                "learning/automation":technical_learning.automation_switch,"learning/retry":technical_learning.retry_submit}
            operation=operations.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"learning_route_not_found"})
            learning_scope=technical_learning.authorize(handler.headers.get("Authorization"),project)
            return handler.json(200,{"ok":True,"result":operation(store,learning_scope,body)})
        if action.startswith("semantic/"):
            operations={"semantic/stage":technical_semantic.stage,"semantic/preview":technical_semantic.preview,
                "semantic/review":technical_semantic.review,"semantic/remove":technical_semantic.remove,
                "semantic/expire":technical_semantic.expire,"semantic/batch":technical_semantic.batch_stage,
                "semantic/index/commit":technical_semantic.index_commit,"semantic/reprocess/preview":technical_semantic.reprocess_preview}
            operation=operations.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"semantic_route_not_found"})
            semantic_scope=technical_semantic.authorize(handler.headers.get("Authorization"),project)
            return handler.json(200,{"ok":True,"result":operation(store,semantic_scope,body)})
        technical_posts={"technical/declare":declare,"technical/retire":retire,
            "technical/reference":structured_reference,"technical/orphan/preview":orphan_preview,
            "technical/correction/preview":correction_preview,"technical/correction/commit":correction_commit,
            "technical/memory/intake":technical_memory.intake,"technical/memory/decide":technical_memory.decide,
            "technical/memory/status":technical_memory.candidate_status,
            "technical/memory/preview":technical_memory.preview,"technical/memory/history":technical_memory.history,
            "technical/memory/acknowledge":technical_memory.acknowledge}
        if action.startswith("technical/"):
            operation=technical_posts.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"technical_route_not_found"})
            technical_scope=authorize_technical(handler.headers.get("Authorization"),project)
            return handler.json(200,{"ok":True,"result":operation(store,technical_scope,body)})
        scope=authorize(handler.headers.get("Authorization"),project)
        e=store.enrollment
        if action=="register":
            result=e.register(scope,body)
        elif action=="review":
            fields(body,{"identity_id","action","revision","operation_key","confirm"})
            if body.pop("confirm") is not True:
                raise ValueError("confirmation_required")
            result=e.review(scope,body["identity_id"],body["action"],body["revision"],body["operation_key"])
        elif action=="associate":
            fields(body,{"source_id","reference","participants","confirm"})
            if body.pop("confirm") is not True:
                raise ValueError("confirmation_required")
            result=e.associate(scope,**body)
        elif action=="rename":
            fields(body,{"identity_id","display_label","revision","operation_key","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.rename(scope,body["identity_id"],body["display_label"],body["revision"],body["operation_key"])
        elif action=="alias":
            fields(body,{"identity_id","source_id","alias","revision","operation_key","confirm"})
            if body.pop("confirm") is not True:
                raise ValueError("confirmation_required")
            result=e.add_alias(scope,body["identity_id"],body["source_id"],body["alias"],body["revision"],body["operation_key"])
        elif action=="merge/preview":
            fields(body,{"source_id","target_id"})
            result=e.merge_preview(scope,**body)
        elif action=="merge/commit":
            fields(body,{"source_id","target_id","preview_token","operation_key","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.merge(scope,body["source_id"],body["target_id"],body["preview_token"],body["operation_key"])
        elif action=="split":
            fields(body,{"correction_id","source_revision","target_revision","operation_key","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.split(scope,body["correction_id"],body["source_revision"],body["target_revision"],body["operation_key"])
        elif action=="privacy/preview":
            fields(body,{"identity_id","action"})
            result=e.privacy_preview(scope,**body)
        elif action=="privacy/commit":
            fields(body,{"identity_id","action","preview_token","operation_key","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.privacy_commit(scope,body["identity_id"],body["action"],body["preview_token"],body["operation_key"])
        elif action=="expire":
            fields(body,{"limit","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.expire_candidates(scope,limit=body["limit"])
        elif action=="reference/validate":
            fields(body,{"source_id","reference"})
            result=e.validate_reference(scope,**body)
        elif action=="import/checkpoint":
            fields(body,{"bundle","preview_token","batch_key","expected_index","limit","confirm"})
            if body.pop("confirm") is not True:
                raise ValueError("confirmation_required")
            result=e.import_checkpoint(scope,**body)
        elif action=="import/preview":
            fields(body,{"bundle"})
            result=e.import_preview(scope,body["bundle"])
        elif action=="import/commit":
            fields(body,{"bundle","preview_token","operation_key","confirm"})
            if body["confirm"] is not True:
                raise ValueError("confirmation_required")
            result=e.import_commit(scope,body["bundle"],body["preview_token"],body["operation_key"])
        else:
            return handler.json(404,{"ok":False,"error":"enrollment_route_not_found"})
        return handler.json(200,{"ok":True,"result":result})
    except PermissionError:
        handler.close_connection=True
        return handler.json(403,{"ok":False,"error":"enrollment_scope_denied"})
    except KeyError:
        return handler.json(404,{"ok":False,"error":"enrollment_record_not_found"})
    except sqlite3.Error:
        handler.close_connection=True
        return handler.json(503,{"ok":False,"error":"enrollment_unavailable"})
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        handler.close_connection=True
        # Only stable codes; no user-supplied strings or raw exception text.
        code=str(exc)
        allowed={"ambiguous_identifier_requires_review","alias_collision_requires_review","invalid_request_fields",
            "unsupported_import_schema","candidate_revision_or_state_changed","stale_identity_revision",
            "unsupported_technical_predicate","incompatible_endpoint_types","declaration_conflict_requires_review",
            "checkpoint_payload_or_grant_changed","import_payload_or_grant_changed","registration_conflict","invalid_or_unauthorized_identity_kind"}
        return handler.json(409,{"ok":False,"error":code if code in allowed else "enrollment_request_rejected"})


def get(handler,store,route,query_string):
    try:
        _route_guard(handler,route)
        if type(query_string) is not str or len(query_string)>4096:
            raise ValueError("invalid_query")
        query=parse_qs(query_string,keep_blank_values=True,strict_parsing=True,max_num_fields=6)
        if any(len(x)!=1 for x in query.values()):
            raise ValueError("invalid_query")
        action=route[len(PREFIX):]
        if action.startswith("runs/"):
            operations={"runs/inventory":technical_runs.inventory,"runs/audit":technical_runs.audit,"runs/alerts":technical_runs.alerts}
            operation=operations.get(action)
            if operation is None:
                return handler.json(404,{"ok":False,"error":"run_route_not_found"})
            if set(query)!={"project","run_id"}:
                raise ValueError("invalid_query")
            run_scope=technical_runs.authorize(handler.headers.get("Authorization"),query["project"][0])
            return handler.json(200,{"ok":True,"result":operation(store,run_scope,query["run_id"][0])})
        if action.startswith("events/"):
            routes={"events/census":({"project"},set()),"events/pending":({"project","consumer","stream"},{"limit"}),
                "events/metrics":({"project"},set()),"events/audit":({"project"},set()),"events/index/audit":({"project"},set())}
            if action not in routes:
                return handler.json(404,{"ok":False,"error":"event_route_not_found"})
            required,optional=routes[action]
            if required-set(query) or set(query)-required-optional:
                raise ValueError("invalid_query")
            event_scope=technical_events.authorize(handler.headers.get("Authorization"),query["project"][0])
            if action=="events/pending":
                result=technical_events.pending(store,event_scope,query["consumer"][0],query["stream"][0],int(query.get("limit",["50"])[0]))
            else:
                operation={"events/census":technical_events.census,"events/metrics":technical_events.metrics,
                    "events/audit":technical_events.audit,"events/index/audit":technical_events.index_audit}[action]
                result=operation(store,event_scope)
            return handler.json(200,{"ok":True,"result":result})
        if action.startswith("learning/"):
            routes={"learning/inventory":{"project","after","limit"},"learning/notifications":{"project","limit"},
                "learning/retry/inventory":{"project"},"learning/automation":{"project"},"learning/audit":{"project"}}
            if action not in routes:
                return handler.json(404,{"ok":False,"error":"learning_route_not_found"})
            if "project" not in query or set(query)-routes[action]:
                raise ValueError("invalid_query")
            learning_scope=technical_learning.authorize(handler.headers.get("Authorization"),query["project"][0])
            if action=="learning/inventory":
                result=technical_learning.inventory(store,learning_scope,query.get("after",[""])[0],int(query.get("limit",["50"])[0]))
            elif action=="learning/notifications":
                result=technical_learning.notifications(store,learning_scope,int(query.get("limit",["50"])[0]))
            elif action=="learning/audit":
                result=technical_learning.audit(store,learning_scope)
            elif action=="learning/retry/inventory":
                result=technical_learning.retry_inventory(store,learning_scope)
            else:
                result=technical_learning.automation_status(store,learning_scope)
            return handler.json(200,{"ok":True,"result":result})
        if action.startswith("semantic/"):
            routes={"semantic/inventory":({"project"},{"after","limit"}),
                "semantic/accepted":({"project"},{"after","limit"}),
                "semantic/search":({"project","subject","property"},{"limit"}),
                "semantic/index/preview":({"project"},set()),"semantic/diagnostics":({"project"},set())}
            if action not in routes:
                return handler.json(404,{"ok":False,"error":"semantic_route_not_found"})
            required,optional=routes[action]
            if required-set(query) or set(query)-required-optional:
                raise ValueError("invalid_query")
            semantic_scope=technical_semantic.authorize(handler.headers.get("Authorization"),query["project"][0])
            if action=="semantic/search":
                result=technical_semantic.search(store,semantic_scope,query["subject"][0],query["property"][0],int(query.get("limit",["50"])[0]))
            elif action=="semantic/index/preview":
                result=technical_semantic.index_preview(store,semantic_scope)
            elif action=="semantic/diagnostics":
                result=technical_semantic.diagnostics(store,semantic_scope)
            else:
                operation=technical_semantic.inventory if action=="semantic/inventory" else technical_semantic.accepted_page
                result=operation(store,semantic_scope,query.get("after",[""])[0],int(query.get("limit",["50"])[0]))
            return handler.json(200,{"ok":True,"result":result})
        if action.startswith("technical/"):
            route_fields={"technical/ontology":({"project"},set()),
                "technical/page":({"project"},{"after","limit"}),
                "technical/walk":({"project","start"},{"depth","limit"}),
                "technical/metrics":({"project"},set()),"technical/integrity":({"project"},set()),
                "technical/audit":({"project"},set()),"technical/legacy":({"project"},{"after","limit"}),
                "technical/memory/lookup":({"project","destination"},{"effective_on","known_at","after","limit"}),
                "technical/memory/candidates":({"project","destination"},{"after","limit"}),
                "technical/memory/reconciliation":({"project","destination"},set()),
                "technical/memory/notifications":({"project","destination"},{"limit"})}
            if action not in route_fields:
                return handler.json(404,{"ok":False,"error":"technical_route_not_found"})
            required,optional=route_fields[action]
            if required-set(query) or set(query)-required-optional:
                raise ValueError("invalid_query")
            technical_scope=authorize_technical(handler.headers.get("Authorization"),query["project"][0])
            if action=="technical/ontology":
                result=ontology(technical_scope)
            elif action=="technical/page":
                result=graph_page(store,technical_scope,query.get("after",[""])[0],int(query.get("limit",["50"])[0]))
            elif action=="technical/walk":
                result=graph_walk(store,technical_scope,query["start"][0],
                    int(query.get("depth",["3"])[0]),int(query.get("limit",["100"])[0]))
            elif action=="technical/metrics":
                result=graph_metrics(store,technical_scope)
            elif action=="technical/audit":
                result=audit_export(store,technical_scope)
            elif action=="technical/legacy":
                result=legacy_page(store,technical_scope,query.get("after",[""])[0],int(query.get("limit",["50"])[0]))
            elif action=="technical/memory/lookup":
                result=technical_memory.lookup(store,technical_scope,query["destination"][0],
                    effective_on=query.get("effective_on",[None])[0],known_at=query.get("known_at",[None])[0],
                    after=query.get("after",[""])[0],limit=int(query.get("limit",["100"])[0]))
            elif action=="technical/memory/candidates":
                result=technical_memory.candidates(store,technical_scope,query["destination"][0],
                    after=query.get("after",[""])[0],limit=int(query.get("limit",["50"])[0]))
            elif action=="technical/memory/reconciliation":
                result=technical_memory.reconciliation(store,technical_scope,query["destination"][0])
            elif action=="technical/memory/notifications":
                result=technical_memory.notifications(store,technical_scope,query["destination"][0],
                    limit=int(query.get("limit",["50"])[0]))
            else:
                result=integrity_scan(store,technical_scope)
            return handler.json(200,{"ok":True,"result":result})
        if action in {"inventory","reconciliation"}:
            required={"project"}
            optional=set()
        elif action in {"page","export"}:
            required={"project"}
            optional={"after","limit","state"}
        else:
            required={"project","identity_id"}
            optional=set()
        if required-set(query) or set(query)-required-optional:
            raise ValueError("invalid_query")
        scope=authorize(handler.headers.get("Authorization"),query["project"][0])
        if action=="inventory":
            result=store.enrollment.inventory(scope)
        elif action=="record":
            result=store.enrollment.get(scope,query["identity_id"][0])
        elif action=="reconciliation":
            result=store.enrollment.reconciliation(scope)
        elif action in {"page","export"}:
            result=store.enrollment.page(scope,after=query.get("after",[""])[0],
                limit=int(query.get("limit",["50"])[0]),state=query.get("state",[None])[0],export=action=="export")
        else:
            return handler.json(404,{"ok":False,"error":"enrollment_route_not_found"})
        return handler.json(200,{"ok":True,"result":result})
    except PermissionError:
        return handler.json(403,{"ok":False,"error":"enrollment_scope_denied"})
    except KeyError:
        return handler.json(404,{"ok":False,"error":"enrollment_record_not_found"})
    except sqlite3.Error:
        return handler.json(503,{"ok":False,"error":"enrollment_unavailable"})
    except (ValueError,TypeError):
        return handler.json(400,{"ok":False,"error":"invalid_enrollment_query"})
