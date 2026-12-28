"""PR37-054: conservative lexical admission for legacy shared cognitive context.

Scope markers can exclude records, never grant access. Unmarked shared records
remain legacy compatibility, not verified project isolation.
"""
import json
import re

SCHEMA="MSC-COGNITIVE-RELEVANCE-1.0"
_TOKEN=re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*",re.I)
_STOP=frozenset("a an and are as at be been by can could did do does for from had has have how i in is it its me my of on or our please should so that the their them then there these they this those to us was we were what when where which who will with would you your".split())
_SCOPE_KEYS=frozenset({"project","project_id","project_ref","project_key","project_namespace",
                      "tenant","tenant_id","namespace","person_ref","session_ref","principal_id"})
_MARKER=re.compile(r"^(?:project|tenant|namespace|person|session|principal)(?:$|[:/_=.-])",re.I)
_PRIVATE=frozenset({"private","restricted","confidential","personal","project-scoped","tenant-scoped"})


def tokens(text):
    if type(text) is not str:
        return set()
    return {m.group(0).lower() for m in _TOKEN.finditer(text)
            if 2<=len(m.group(0))<=64 and m.group(0).lower() not in _STOP}


def scope_allowed(record):
    if type(record) is not dict:
        return False
    for key,value in record.items():
        if type(key) is not str:
            return False
        if key.casefold() in _SCOPE_KEYS and value is not None:
            return False
    tags=record.get("tags",[])
    if type(tags) is not list or any(type(t) is not str for t in tags):
        return False
    labels=tags+[record.get("source_kind"),record.get("source_ref"),record.get("kind")]
    for label in labels:
        if label is None:
            continue
        if type(label) is not str:
            return False
        label=label.strip().casefold()
        if label in _PRIVATE or _MARKER.match(label):
            return False
    # Inspect structured scope metadata beyond World Model state, never
    # parse prose or treat an unmarked record as an authorization grant.
    stack=[]
    for field in ("state","metadata","provenance","scope"):
        value=record.get(field)
        if value is None:
            continue
        if field!="state" and type(value) not in (dict,list):
            return False
        stack.append(value)
    visited=0
    while stack:
        value=stack.pop()
        visited+=1
        if visited>4096:
            return False
        if type(value) is dict:
            if len(value)+len(stack)+visited>4096:
                return False
            for key,item in value.items():
                if type(key) is not str or (key.casefold() in _SCOPE_KEYS and item is not None):
                    return False
                if key.casefold()=="tags":
                    if type(item) is not list or len(item)>4096:
                        return False
                    for label in item:
                        if type(label) is not str:
                            return False
                        label=label.strip().casefold()
                        if label in _PRIVATE or _MARKER.match(label):
                            return False
                stack.append(item)
        elif type(value) is list:
            if len(value)+len(stack)+visited>4096:
                return False
            stack.extend(value)
    return True


def overlap(goal,record):
    """Objective tokens only; observations and instructions cannot broaden admission."""
    query=tokens(goal)
    if not query:
        return 0
    pieces=[record.get(k,"") for k in ("subject","content","name","kind")]
    pieces.extend(record.get("tags",[]))
    if "state" in record:
        try:
            pieces.append(json.dumps(record["state"],sort_keys=True,ensure_ascii=True,allow_nan=False))
        except (TypeError,ValueError,RecursionError):
            return 0
    return len(query & tokens(" ".join(v for v in pieces if type(v) is str)))


def receipt(scope_excluded,irrelevant_excluded,selected):
    return {"schema":SCHEMA,"scope_excluded":scope_excluded,"irrelevant_excluded":irrelevant_excluded,
            "selected":selected,"objective_overlap_required":True,"legacy_scope_markers_checked":True,
            "project_isolation_verified":False,"source_grants_verified":False}


def measure(selected,relevant,forbidden):
    """Labeled synthetic evaluation only; duplicate IDs cannot inflate results."""
    selected,relevant,forbidden=set(selected),set(relevant),set(forbidden)
    true=len(selected & relevant)
    return {"precision":true/len(selected) if selected else 0.0,
            "recall":true/len(relevant) if relevant else 0.0,
            "unauthorized_selected":len(selected & forbidden),
            "selected":len(selected)}
