"""PR37-038: evidence-only health reconstruction preview, never a restore.

A surviving check proves only that the stored check exists and passes shape
validation. It does not prove that the original run was complete or authentic.
"""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
from urllib.parse import parse_qs

from services.system.msc_master_ownership import owned_path, OwnershipError
from services.system.msc_master_record_integrity import inspect_record, strict_object
from services.system.msc_master_state_export import authorize, GRANTS_ENV

RECONSTRUCTION_PATH = "/api/master/reconstruction-preview"
RECONSTRUCTION_GRANTS = "MSC_MASTER_RECONSTRUCTION_GRANTS"
MAX_CHECKS = 200
_RUN_ID = re.compile(r"[A-Za-z0-9_-]{1,128}\Z")


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
                                    ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def preview(path, header, query, *, environ=None):
    env = os.environ if environ is None else environ
    # Reuse the audited policy parser, but never the export policy itself.
    authorize(header,"health",environ={GRANTS_ENV:env.get(RECONSTRUCTION_GRANTS,"[]")})
    if type(query) is not str or len(query)>256:
        raise ValueError("invalid_reconstruction_query")
    args = parse_qs(query,keep_blank_values=True,strict_parsing=True,max_num_fields=1)
    if set(args)!={"run_id"} or len(args["run_id"])!=1 or not _RUN_ID.fullmatch(args["run_id"][0]):
        raise ValueError("invalid_reconstruction_run")
    run_id = args["run_id"][0]
    path = Path(path)
    if path.name!="master.db":
        raise ValueError("invalid_reconstruction_store")
    path = owned_path(path.parent,"server",path.name)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.5)) as con:
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        parent=con.execute("SELECT * FROM health_runs WHERE id=?",(run_id,)).fetchone()
        rows=con.execute("SELECT * FROM health_checks WHERE run_id=? ORDER BY id LIMIT ?",
                         (run_id,MAX_CHECKS+1)).fetchall()
    truncated=len(rows)>MAX_CHECKS
    counts={"passed":0,"warnings":0,"failures":0}
    held=0
    sources=[]
    for row in rows[:MAX_CHECKS]:
        raw=dict(row)
        result=inspect_record("health_checks",raw)
        if not result["usable"]:
            held+=1
            sources.append({"reference":result["record_reference"],"state":"held"})
            continue
        counts[{"pass":"passed","warn":"warnings","fail":"failures"}[result["status"]]]+=1
        sources.append({"reference":_digest(raw["id"]),"state":result["status"],
                        "record_digest":_digest({key:raw[key] for key in
                            ("id","run_id","status","name","target","message","evidence")})})
    observed=sum(counts.values())
    parent_state="missing"
    expected=None
    if parent is not None:
        checked=inspect_record("health_runs",dict(parent))
        parent_state="validated" if checked["usable"] else "held"
        if checked["usable"]:
            expected=strict_object(parent["summary"])
    gaps=[]
    if parent_state!="validated":
        gaps.append("original_run_"+parent_state)
    if not rows:
        gaps.append("no_surviving_checks")
    if held:
        gaps.append("invalid_checks_held")
    if truncated:
        gaps.append("check_budget_exceeded")
    if expected is not None and (expected["checks"]!=observed or any(expected[k]!=counts[k] for k in counts)):
        gaps.append("original_summary_disagrees")
    # A matching parent gives consistency evidence, never historical authenticity.
    reconciled=expected is not None and not gaps
    proposed={"checks":observed,**counts} if observed else None
    candidate={"scope":"surviving_validated_checks_only","summary":proposed,
               "original_status":parent["status"] if reconciled else None,
               "original_created_at":None,"original_duration_ms":None,
               "historical_completeness_verified":False}
    receipt={"run_reference":_digest(run_id),"parent_state":parent_state,
             "source_count":observed,"held_count":held,"sources":sources,
             "gaps":gaps,"candidate":candidate}
    return {"schema":"MSC-MASTER-RECONSTRUCTION-PREVIEW-1.0",
            "status":"consistent_existing_evidence" if reconciled else "partial_evidence" if observed else "unknown",
            **receipt,"correction_receipt":{"digest":_digest(receipt),"algorithm":"sha256",
                "persisted":False,"authenticity_verified":False},
            "review_required":True,"read_only":True,"reconstruction_performed":False,
            "writes_supported":False,"grants_authority":False}


def reconstruction_http(handler,path,query):
    try:
        headers=handler.headers.get_all("Authorization",[])
        if len(headers)!=1:
            raise PermissionError()
        return handler.json(200,preview(path,headers[0],query))
    except PermissionError:
        return handler.json(403,{"ok":False,"error":"reconstruction_denied"})
    except ValueError:
        return handler.json(400,{"ok":False,"error":"invalid_reconstruction_request"})
    except (OSError,sqlite3.Error,OwnershipError):
        return handler.json(503,{"ok":False,"error":"reconstruction_unavailable"})
