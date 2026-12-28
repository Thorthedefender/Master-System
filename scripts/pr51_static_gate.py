"""Manual, bounded static checks for selected MSC PR51 source contracts.

No runtime import, service start, workflow, deployment, or script execution.
External parsers only parse source. An unavailable parser is a held check.
Run: python -m scripts.pr51_static_gate
"""
from __future__ import annotations
import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing

from scripts import pr51_evidence_index

SCHEMA="MSC-PR51-STATIC-GATE-1.0"
ROOT=Path(__file__).resolve().parents[1]
MAX_SOURCE_BYTES=4*1024*1024
PYTHON_FILES=("server.py","server_integrated.py","server_attention_integrated.py","server_runtime.py",
              "services/system/msc_master_startup_migrations.py","scripts/pr51_evidence_index.py")
WEB="apps/master-system/web/"
ROUTES=WEB+"route-contracts/master-route-normalization.json"
GAPS=WEB+"route-contracts/master-route-normalization-gaps.json"
JSON_SCHEMAS=("services/ingest/contracts/msc-ingest-manifest-v1.schema.json",
              "services/ingest/contracts/msc-ingest-promotion-envelope-v1.schema.json")
JAVASCRIPT=tuple(WEB+"assets/"+p for p in ("dashboard.js","calendar.js","inspection-snapshot.js"))
SHELL=tuple("ops/auto-update/"+p for p in ("check-main.sh","ci-legacy-upgrade.sh","deploy-main.sh","stage-client-artifact.sh"))
POWERSHELL=tuple("ops/auto-update/"+p for p in ("check-main.ps1","deploy-main.ps1","install-pull-checker.ps1","stage-client-artifact.ps1"))

class Held(ValueError):
    pass

def source(root,relative):
    path=root/relative
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
        raise Held("source_missing_or_invalid")
    if path.stat().st_size>MAX_SOURCE_BYTES:
        raise Held("source_size_limit")
    return path

def _object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key]=value
    return result

def _bad_constant(value):
    raise ValueError("nonfinite_json")

def strict_json(root,relative):
    return json.loads(source(root,relative).read_text(encoding="utf-8"),
                      object_pairs_hook=_object,parse_constant=_bad_constant)

def _schema_refs(node,root):
    if isinstance(node,dict):
        if "$dynamicRef" in node or "$recursiveRef" in node:
            raise ValueError("unreviewed_dynamic_schema_reference")
        if "$ref" in node:
            ref=node["$ref"]
            if type(ref) is not str or not ref.startswith("#/"):
                raise ValueError("unreviewed_schema_reference")
            target=root
            for part in ref[2:].split("/"):
                target=target[part.replace("~1","/").replace("~0","~")]
            if type(target) not in (dict,bool):
                raise ValueError("invalid_schema_reference")
        for child in node.values():
            _schema_refs(child,root)
    elif isinstance(node,list):
        for child in node:
            _schema_refs(child,root)

def check_schema(root,relative):
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        raise Held("schema_validator_unavailable") from None
    value=strict_json(root,relative)
    if (type(value) is not dict or value.get("$schema")!="https://json-schema.org/draft/2020-12/schema"
            or value.get("type")!="object" or "schema" not in value.get("required",[])):
        raise ValueError("schema_contract_held")
    _schema_refs(value,value)
    Draft202012Validator.check_schema(value)
    return {"draft":"2020-12","external_reference_resolution":False}

def check_routes(root):
    contract=strict_json(root,ROUTES);gaps=strict_json(root,GAPS)
    def inventory(doc, *, gap):
        if (type(doc) is not dict or doc.get("route_prefix")!="/master"
                or type(doc.get("routes")) is not list or not 1<=len(doc["routes"])<=512):
            raise ValueError("route_contract_shape")
        result={}
        for item in doc["routes"]:
            if type(item) is not dict:
                raise ValueError("route_row_shape")
            route=item.get("route")
            if type(route) is not str or not re.fullmatch(r"/master(?:/[a-z0-9-]+)*",route):
                raise ValueError("route_not_normalized")
            expected=WEB+"routes"+route+"/index.html"
            if item.get("file")!=expected or route in result:
                raise ValueError("route_path_or_duplicate")
            if not gap and item.get("normalized_prefix") is not True:
                raise ValueError("route_prefix_unverified")
            if source(root,expected).stat().st_size==0:
                raise ValueError("route_file_empty")
            result[route]=expected
        return result
    declared=inventory(contract,gap=False)
    reviewed=inventory(gaps,gap=True)
    if (declared!=reviewed or gaps.get("source_contract")!=ROUTES
            or type(gaps.get("route_count")) is not int or gaps["route_count"]!=len(declared)):
        raise ValueError("route_contract_gap_mismatch")
    return {"declared_routes":len(declared),"actual_serving_verified":False}

def check_migrations(root):
    path=source(root,"services/system/msc_master_startup_migrations.py")
    tree=ast.parse(path.read_text(encoding="utf-8"))
    steps=[n.value for n in tree.body if isinstance(n,ast.Assign) and any(
        isinstance(t,ast.Name) and t.id=="_STEPS" for t in n.targets)]
    if len(steps)!=1 or not isinstance(steps[0],ast.Tuple):
        raise ValueError("migration_registry_shape")
    graph={}
    with closing(sqlite3.connect(":memory:")) as con:
        for call in steps[0].elts:
            if (not isinstance(call,ast.Call) or not isinstance(call.func,ast.Name)
                    or call.func.id!="Migration" or len(call.args)!=3 or call.keywords):
                raise ValueError("migration_registry_nonliteral")
            name,requires,ddl=(ast.literal_eval(a) for a in call.args)
            if (type(name) is not str or not name or name in graph or type(requires) is not tuple
                    or any(type(x) is not str for x in requires) or len(set(requires))!=len(requires)
                    or type(ddl) is not tuple or not ddl):
                raise ValueError("migration_registry_shape")
            graph[name]=requires
            for statement in ddl:
                if type(statement) is not str or not statement.startswith("CREATE TABLE IF NOT EXISTS "):
                    raise ValueError("unreviewed_migration_statement")
                # Parse/compile only. EXPLAIN emits VM code; no DDL is executed.
                con.execute("EXPLAIN "+statement).fetchall()
    visiting=set();visited=set()
    def visit(name):
        if name not in graph or name in visiting:
            raise ValueError("migration_dependency_invalid")
        if name in visited:
            return
        visiting.add(name)
        for requirement in graph[name]:
            visit(requirement)
        visiting.remove(name);visited.add(name)
    if not graph or len(graph)>128:
        raise ValueError("migration_catalog_limit")
    for name in graph:
        visit(name)
    return {"migration_steps":len(graph),"ddl_executed":False}

def static_parser(root,relative,kind):
    path=source(root,relative).resolve()
    executable={"javascript":"node","shell":"bash","powershell":"pwsh"}[kind]
    located=shutil.which(executable)
    if located is None:
        raise Held("parser_unavailable")
    env={"PATH":os.environ.get("PATH",""),"LC_ALL":"C","MSC_STATIC_FILE":str(path)}
    if kind=="javascript":
        args=[located,"--check",str(path)]
    elif kind=="shell":
        args=[located,"--noprofile","--norc","-n",str(path)]
    else:
        # ParseFile constructs an AST; the selected script is never invoked.
        args=[located,"-NoLogo","-NoProfile","-NonInteractive","-Command",
              "$tokens=$null; $errors=$null; [System.Management.Automation.Language.Parser]::ParseFile($env:MSC_STATIC_FILE,[ref]$tokens,[ref]$errors) | Out-Null; if($errors.Count -ne 0){exit 1}; exit 0"]
    try:
        process=subprocess.run(args,env=env,cwd=root,stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,check=False)
    except (OSError,subprocess.TimeoutExpired):
        raise Held("parser_unavailable_or_timeout") from None
    if process.returncode!=0:
        raise ValueError("syntax_rejected")
    return {"parser":executable,"script_executed":False}

def _check_ledger(root):
    result=pr51_evidence_index.build_index(pr51_evidence_index.read_docs(root/"docs/planning/pr37-follow-up"))
    if len(result["transactions"])!=500 or result["formal_verified"]!=0:
        raise ValueError("evidence_inventory_mismatch")
    return {"original_transactions":len(result["transactions"]),"formal_verified":result["formal_verified"]}

def check(root=ROOT):
    root=Path(root)
    checks=[]
    def run(label,func):
        try:
            row={"check":label,"status":"passed",**(func() or {})}
        except Held as exc:
            row={"check":label,"status":"held","reason":str(exc)}
        except Exception:
            row={"check":label,"status":"failed","reason":"static_validation_failed"}
        checks.append(row)
    for path in PYTHON_FILES:
        run("python:"+path,lambda p=path: (compile(source(root,p).read_text(encoding="utf-8"),p,"exec",dont_inherit=True) and {}))
    for path in JSON_SCHEMAS:
        run("schema:"+path,lambda p=path:check_schema(root,p))
    run("route_contract",lambda:check_routes(root))
    run("migration_registry",lambda:check_migrations(root))
    for kind,paths in (("javascript",JAVASCRIPT),("shell",SHELL),("powershell",POWERSHELL)):
        for path in paths:
            run(kind+":"+path,lambda p=path,k=kind:static_parser(root,p,k))
    run("evidence_ledger",lambda:_check_ledger(root))
    counts={state:sum(row["status"]==state for row in checks) for state in ("passed","failed","held")}
    status="failed" if counts["failed"] else "held" if counts["held"] else "passed"
    return {"schema":SCHEMA,"status":status,"counts":counts,"checks":checks,
            "scope":"fixed_selected_source_contracts","full_repository_verified":False,
            "live_host_verified":False,"deployment_authorized":False}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    report=check()
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"]=="passed" else 2

if __name__=="__main__":
    raise SystemExit(main())
