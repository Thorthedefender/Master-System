"""PR37-062: bounded typed claim graph for retained native evidence.

Claims are observations, declarations or hypotheses, not established truth.
Only identical structured addresses are compared. No name/alias joining,
free-text entailment, automatic winner or confidence aggregation.
"""
import hashlib
import json
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_rule_applicability import check_condition, applicable
from services.fabric.msc_rule_precedence import ordered_rules
from services.fabric.msc_reasoning_termination import Progress
from services.fabric.msc_source_authority import source_descriptor

SCHEMA="MSC-COGNITIVE-CONTRADICTION-GRAPH-1.0"
MAX_CLAIMS=512
MAX_BYTES=524288


def typed_equal(a,b):
    return canonical(a)==canonical(b)


def build_graph(evidence,world):
    if type(evidence) is not dict or type(world) is not dict:
        raise ValueError("invalid_claim_projection")
    for field in ("observations","declarations","hypotheses"):
        rows=evidence.get(field)
        if type(rows) is not list:
            raise ValueError("invalid_claim_projection")
        if len(rows)>MAX_CLAIMS:
            raise ValueError("contradiction_scan_budget_exceeded")
        if any(type(row) is not dict or "key" not in row or "value" not in row for row in rows):
            raise ValueError("invalid_claim_projection")
    entities=world.get("relevant_entities",[])
    if type(entities) is not list or (world.get("snapshot") is not None and type(world["snapshot"]) is not dict):
        raise ValueError("invalid_claim_projection")
    if len(entities)>MAX_CLAIMS:
        raise ValueError("contradiction_scan_budget_exceeded")
    if any(type(entity) is not dict or any(entity.get(field) is not None and type(entity[field]) is not dict
            for field in ("freshness","temporal")) for entity in entities):
        raise ValueError("invalid_claim_projection")
    groups={}
    count=0
    used=0
    def add(address,value,lane,identity,origin,status):
        nonlocal count,used
        if type(address[-1]) is not str or not 1<=len(address[-1])<=120:
            raise ValueError("invalid_claim_address")
        key=canonical(address).decode("ascii")
        claim={"value":value,"value_type":type(value).__name__,"source":lane,
               "authority":source_descriptor(lane,identity),"origin":origin,
               "status":status,"verified":False}
        try:
            # Preserve the exact reviewed values rather than mutable source objects.
            claim=json.loads(canonical(claim))
            claim["claim_id"]=hashlib.sha256(canonical([address,claim])).hexdigest()
        except (TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
            raise ValueError("invalid_claim_projection") from None
        count+=1
        used+=len(canonical([address,claim]))
        if count>MAX_CLAIMS or used>MAX_BYTES:
            raise ValueError("contradiction_scan_budget_exceeded")
        groups.setdefault(key,{"address":address,"claims":[]})["claims"].append(claim)
    for row in evidence["observations"]:
        add(["cycle",row["key"]],row["value"],"reported_observation","cycle_input",
            {"kind":"observation","key":row["key"]},"reported")
    for row in evidence["declarations"]:
        add(["cycle",row["key"]],row["value"],"runtime_declaration","native_cycle",
            {"kind":"runtime","key":row["key"]},"declared")
    for row in evidence["hypotheses"]:
        add(["cycle",row["key"]],row["value"],"rule_hypothesis",
            str(row.get("rule_id"))+":"+str(row.get("round")),
            {"kind":"rule","rule_id":row.get("rule_id"),"round":row.get("round"),"key":row["key"]},
            row.get("status","candidate"))
    for entity in world.get("relevant_entities",[]):
        eid=entity.get("entity_id")
        if type(eid) is not str or not 1<=len(eid)<=256 or type(entity.get("state")) is not dict:
            raise ValueError("invalid_world_claim_reference")
        lane="world_receipt" if (entity.get("freshness") or {}).get("current_evidence_eligible") is True else "legacy_unknown"
        for key,value in entity["state"].items():
            add(["world",eid,key],value,lane,eid,
                {"kind":"world_entity","entity_id":eid,"key":key,"source_ref":entity.get("source_ref"),
                 "snapshot_revision":(world.get("snapshot") or {}).get("revision"),
                 "effective_at":(entity.get("temporal") or {}).get("effective_at")},"reported")
    disagreements=[]
    for key,group in sorted(groups.items()):
        claims=group["claims"]
        known={canonical(x["value"]) for x in claims if x["value"] is not None}
        unknown=any(x["value"] is None for x in claims)
        if len(known)<2 and not (unknown and known):
            continue
        address=group["address"]
        disagreements.append({"address":address,"address_key":key,
            "claim_key":address[-1] if address[0]=="cycle" else "world:"+key,
            "kind":"competing_typed_values" if len(known)>1 else "unknown_vs_reported",
            "candidates":sorted(claims,key=lambda x:x["claim_id"]),
            "status":"unresolved","winner":None,"grants_authority":False})
    result={"schema":SCHEMA,"scanned_claims":count,"scanned_bytes":used,"groups_compared":len(groups),
            "disagreements":disagreements,"count":len(disagreements),
            "scan_complete_for_projection":True,"complete_external_evidence_verified":False,
            "free_text_interpreted":False,"automatic_winner":None,"grants_authority":False}
    if len(canonical(result))>MAX_BYTES:
        raise ValueError("contradiction_graph_budget_exceeded")
    return result


def guarded_rounds(facts,rules,max_rounds,protected,blocked_key,compare,*,termination=None):
    """Collect proposals against a frozen round; on disagreement hold derivations.

    Even earlier derived facts are withheld if a later round conflicts. The
    original seed remains unchanged, with all attempted proposals in trace.
    """
    rules=ordered_rules(rules)
    seed=json.loads(canonical(facts))
    current=json.loads(canonical(facts))
    trace=[]
    fired=set()
    contested=set()
    proposed_count=0
    trace_bytes=0
    progress=Progress(seed,max_rounds) if termination is not None else None
    reason="round_limit"
    for round_no in range(1,max_rounds+1):
        proposals={}
        new_rows=[]
        for rule in rules:
            if not rule["enabled"] or rule["rule_id"] in fired:
                continue
            checks=[check_condition(current,condition) for condition in rule["when"]]
            if not applicable(checks):
                continue
            proposed=dict(rule["then"])
            proposed_count+=len(proposed)
            if proposed_count>MAX_CLAIMS or len(trace)+len(new_rows)>=MAX_CLAIMS:
                raise ValueError("native_rule_proposal_budget_exceeded")
            row={"round":round_no,"rule_id":rule["rule_id"],"name":rule["name"],"priority":rule["priority"],
                 "checks":checks,"proposed":proposed,"derived":{},"held":{}}
            trace_bytes+=len(canonical(row))
            if trace_bytes>MAX_BYTES:
                raise ValueError("native_rule_trace_budget_exceeded")
            new_rows.append(row)
            fired.add(rule["rule_id"])
            for key,value in proposed.items():
                if (blocked_key is not None and blocked_key(key)) or (key in protected and key not in current):
                    row["held"][key]=value
                    continue
                proposals.setdefault(key,[]).append((row,value))
        for key,items in proposals.items():
            values={canonical(value) for _,value in items}
            if key in current:
                values.add(canonical(current[key]))
            if len(values)>1:
                contested.add(key)
        if contested:
            trace.extend(new_rows)
            # Hold every hypothesis, including dependent earlier derivations.
            for row in trace:
                row["held"]={**row["held"],**row["proposed"]}
                row["derived"]={}
            if len(canonical(trace))>MAX_BYTES:
                raise ValueError("native_rule_trace_budget_exceeded")
            if progress is not None:
                progress.observe(round_no,current,0)
                termination.update(progress.finish("conflict",seed))
            return seed,trace,sorted(contested),True
        changed=False
        new_keys=0
        for key,items in proposals.items():
            if key in current or key in protected:
                continue
            value=items[0][1]
            current[key]=value
            for row,_ in items:
                row["derived"][key]=value
            changed=True
            new_keys+=1
        trace.extend(new_rows)
        repeated=progress.observe(round_no,current,new_keys) if progress is not None else False
        if not changed:
            reason="fixed_point"
            break
        if repeated:
            reason="repeated_state"
            break
    if len(canonical(trace))>MAX_BYTES:
        raise ValueError("native_rule_trace_budget_exceeded")
    if progress is not None:
        held=reason!="fixed_point"
        if held:
            for row in trace:
                row["held"]={**row["held"],**row["proposed"]}
                row["derived"]={}
            current=seed
            if len(canonical(trace))>MAX_BYTES:
                raise ValueError("native_rule_trace_budget_exceeded")
        termination.update(progress.finish(reason,current))
        return current,trace,[],held
    return current,trace,[],False
