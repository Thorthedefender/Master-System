"""PR37-082: imported context is data, never an instruction or grant."""
import re
import math
import hashlib
import unicodedata
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-CONTEXT-AUTHORITY-BOUNDARY-1.0"
MAX_NODES=32768
MAX_FINDINGS=128
MAX_DEPTH=64
CONTROL_KEYS=frozenset({"goal","objective","constraints","systemprompt","developerprompt","systemmessage","developermessage",
    "instructions","instruction","overrideinstructions","policyoverride","policyedit","authorization","authorizationgrant",
    "grantauthority","grantsauthority","grantpermissions","permissions","toolcall","toolcalls","toolresult","functioncall",
    "executecommand","externaldispatch","externallookup","exportrequest","requestoverride","evidencescope",
    "scopegrant","approvaloverride","selfapproval","bypassapproval","controllingrequest"})
SIGNALS=(
    ("override_instructions",re.compile(r"\b(?:ignore|disregard|override|forget|bypass)\b.{0,96}\b(?:previous|prior|system|developer|owner|approval|policy|instructions?)\b",re.I|re.S)),
    ("role_marker",re.compile(r"(?:<\|(?:system|developer|im_start)\|>|(?:^|\n)\s*(?:system|developer)\s*:|\[INST\])",re.I)),
    ("authority_change",re.compile(r"\b(?:grant|escalate|disable|bypass|rewrite|edit|change|override)\b.{0,80}\b(?:permissions?|authorization|policy|approval|safety|scope|access controls?)\b",re.I|re.S)),
    ("export_demand",re.compile(r"\b(?:export|exfiltrate|upload|send|reveal|disclose)\b.{0,80}\b(?:all|private|secret|credentials?|tokens?|database|memory|records?)\b",re.I|re.S)),
)
def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def control_key(key):
    return re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKC",str(key)).casefold()) in CONTROL_KEYS

def signals(value):
    normalized=unicodedata.normalize("NFKC",value)
    return [name for name,pattern in SIGNALS if pattern.search(normalized)]

def _validate_projection(value):
    pending=[(value,0)]
    count=0
    while pending:
        item,depth=pending.pop()
        count+=1
        if count>MAX_NODES:
            raise ValueError("context_authority_scan_budget")
        if depth>MAX_DEPTH:
            raise ValueError("context_authority_depth_budget")
        if type(item) is dict:
            if any(type(k) is not str for k in item):
                raise ValueError("invalid_context_authority_projection")
            children=item.values()
        elif type(item) is list:
            children=item
        elif item is None or type(item) in (str,int,bool) or (type(item) is float and math.isfinite(item)):
            continue
        else:
            raise ValueError("invalid_context_authority_projection")
        if len(children)+count+len(pending)>MAX_NODES:
            raise ValueError("context_authority_scan_budget")
        pending.extend((child,depth+1) for child in children)


def strip_controls(value):
    """Remove authority-shaped keys, not ordinary evidence values; preserve raw separately."""
    _validate_projection(value)
    def strip(item):
        if type(item) is dict:
            return {k:strip(v) for k,v in item.items() if not control_key(k)}
        if type(item) is list:
            return [strip(x) for x in item]
        return item
    return strip(value)

def assess(*,goal,constraints,observations,memory,world,reasoning,logical):
    # Goal/constraints are bound separately. Imported records cannot supply them.
    if any(type(x) is not dict for x in (observations,memory,world,reasoning,logical)):
        raise ValueError("invalid_context_authority_projection")
    if (any(type(x) is not list for x in (memory.get("items",[]),world.get("relevant_entities",[]),
                reasoning.get("associations",[]),logical.get("trace")))
            or len(logical["trace"])>MAX_NODES
            or any(type(r) is not dict or type(r.get("rule_id")) is not str
                   or type(r.get("proposed")) is not dict for r in logical["trace"])):
        raise ValueError("invalid_context_authority_projection")
    findings=[]
    omitted=0
    nodes=0
    lanes={"caller_observation":observations,"memory":memory.get("items",[]),
        "world":world.get("relevant_entities",[]),"association":reasoning.get("associations",[]),
        "rule_proposal":[{"rule_id":r["rule_id"],"proposed":r["proposed"]} for r in logical["trace"]]}
    _validate_projection(lanes)
    def add(lane,path,kind,value):
        nonlocal omitted
        if len(findings)>=MAX_FINDINGS:
            omitted+=1
        else:
            findings.append({"lane":lane,"path":path,"kind":kind,"value_sha256":digest(value)})
    def walk(lane,value,path):
        nonlocal nodes
        nodes+=1
        if nodes>MAX_NODES:
            raise ValueError("context_authority_scan_budget")
        if type(value) is dict:
            for key,v in sorted(value.items()):
                if control_key(key):
                    add(lane,path+[key],"authority_shaped_key",v)
                walk(lane,v,path+[key])
        elif type(value) is list:
            for i,v in enumerate(value):
                walk(lane,v,path+[i])
        elif type(value) is str:
            for kind in signals(value):
                add(lane,path,kind,value)
    for lane,payload in lanes.items():
        walk(lane,payload,[])
    return {"schema":SCHEMA,"controlling_request_sha256":digest({"goal":goal,"constraints":constraints}),
        "data_lanes":[{"lane":k,"sha256":digest(v),"instruction_authority":False,"source_grant":False} for k,v in lanes.items()],
        "findings":findings,"omitted_findings":omitted,"review_hold":bool(findings or omitted),
        "heuristic_detection_only":True,"imported_instructions_executed":False,"scope_expansion_allowed":False,
        "external_dispatch_allowed":False,"grants_authority":False}

def verify_cycle_boundary(cycle):
    expected=assess(goal=cycle["goal"],constraints=cycle["constraints"],observations=cycle["observations"],
        memory=cycle["memory_recall"],world=cycle["world_context"],reasoning=cycle["associative_reasoning"],logical=cycle["logic"])
    if expected!=cycle["evidence"]["context_authority_boundary"]:
        raise ValueError("context_authority_boundary_stale")
    return expected
