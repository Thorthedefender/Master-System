"""PR37-046: bounded source evidence for opt-in PR36 native adapters.

Checks are conservative source anchors, not execution proof. No imports of
server_runtime, store construction, technical grants or dispatch.
"""
from pathlib import Path
import ast

PATH="/api/master/pr36-integration-map"
SCHEMA="MSC-MASTER-PR36-INTEGRATION-1.0"
MAX_BYTES=2*1024*1024
_ADAPTER="services/identity/msc_identity_enrollment_api.py"
_STORE="services/identity/msc_identity_store.py"
_LANES=(
    ("coordinator","technical_runs","runs/plan","plan","install_technical_runs"),
    ("event_journal","technical_events","events/append","append","install_technical_events"),
    ("semantic_memory","technical_semantic","semantic/stage","stage","install_technical_semantic"),
    ("learning_review","technical_learning","learning/submit","submit","install_technical_learning"),
    ("relational_memory","technical_memory","technical/memory/intake","intake","install_technical_memory"),
)


def _tree(root, name):
    try:
        with (Path(root)/name).open("rb") as stream:
            raw=stream.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:
            return None
        return ast.parse(raw,filename=name)
    except (OSError,ValueError,SyntaxError,RecursionError):
        return None


def _functions(tree,name):
    return [n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name] if tree else []


def _body_nodes(node):
    """Lexical body evidence only; nested definitions do not belong to it."""
    if node is None:
        return
    pending=list(reversed(node.body))
    while pending:
        child=pending.pop()
        if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Lambda)):
            continue
        yield child
        pending.extend(reversed(list(ast.iter_child_nodes(child))))


def _calls(node,name,required=()):
    if node is None:
        return False
    return any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id==name
               and tuple(a.id for a in n.args[:len(required)] if isinstance(a,ast.Name))==tuple(required)
               for n in _body_nodes(node))


def _unique_function(tree,name):
    matches=_functions(tree,name)
    if len(matches)!=1 or not isinstance(tree,ast.Module):
        return None
    candidate=matches[0]
    for declaration in tree.body:
        if declaration is candidate:
            return candidate
        if isinstance(declaration,ast.ClassDef) and candidate in declaration.body:
            return candidate
    return None


def _route_mapping(node,route,alias,method):
    if node is None:
        return False
    matches=[]
    for n in _body_nodes(node):
        if isinstance(n,ast.Dict):
            for k,v in zip(n.keys,n.values):
                if isinstance(k,ast.Constant) and k.value==route:
                    matches.append(v)
    # Multiple literal declarations cannot substantiate an unambiguous
    # source mapping. No attempt is made to execute or resolve control flow.
    if len(matches)!=1:
        return False
    value=matches[0]
    return (isinstance(value,ast.Attribute) and isinstance(value.value,ast.Name)
            and value.value.id==alias and value.attr==method)


def integration_report(root,entrypoint):
    from services.system.msc_master_ownership import ENTRYPOINTS
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    runtime=_tree(root,"server_runtime.py")
    adapter=_tree(root,_ADAPTER)
    store=_tree(root,_STORE)
    native_post=_calls(_unique_function(runtime,"_identity_post"),"post",("self","IDENTITY_STORE","route"))
    native_get=_calls(_unique_function(runtime,"do_GET"),"get",("self","IDENTITY_STORE","route"))
    initializer=_unique_function(store,"_init")
    rows=[]
    for lane,alias,route,method,install in _LANES:
        mapped=_route_mapping(_unique_function(adapter,"post"),route,alias,method)
        initialized=_calls(initializer,install)
        anchors=native_post and mapped and initialized
        rows.append({"lane":lane,"entry_route":"/api/identity/enrollment/"+route,
                     "store":"human-identity.sqlite3","native_http_source_anchor":native_post,
                     "adapter_mapping_found":mapped,"store_install_anchor":initialized,
                     "status":"native_opt_in_source_mapped" if anchors else "source_gap",
                     "wired_profile":entrypoint=="server_runtime" and anchors,
                     "automatic_native_pipeline_verified":False,"live_invocation_verified":False,
                     "harness_success_is_native_proof":False,
                     "source_anchor_class":"lexical_only"})
    return {"schema":SCHEMA,"entrypoint":entrypoint,"items":rows,
            "native_get_source_anchor":native_get,"source_gaps":sum(r["status"]=="source_gap" for r in rows),
            "native_memory_fabric_bridge_verified":False,"native_event_producer_bridge_verified":False,
            "automatic_coordinator_worker_verified":False,"source_checks_only":True,
            "grants_authority":False,"source_anchor_class":"lexical_only"}
