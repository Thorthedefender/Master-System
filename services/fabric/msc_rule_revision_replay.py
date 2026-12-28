"""PR37-076: immutable rule/evidence snapshot and deterministic read-only replay."""
import hashlib
import json
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_contradiction_graph import guarded_rounds
from services.fabric.msc_counterexample_search import search
from services.fabric.msc_rule_precedence import ordered_rules, receipt as precedence_receipt

SCHEMA="MSC-RULE-REVISION-REPLAY-1.0"
LEGACY_ENGINE="guarded-rounds-075-typed-applicability-074-v1"
ENGINE="guarded-rounds-087-termination-v2"
MAX_BYTES=1310720

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def pin(seed,rules,max_rounds,protected,blocked_key,native):
    rules=ordered_rules(rules)
    keys=sorted({k for r in rules for k in r["then"]})
    blocked=[k for k in keys if blocked_key is not None and blocked_key(k)]
    data={"schema":SCHEMA,"engine":ENGINE,"seed":seed,"rules":rules,"max_rounds":max_rounds,
          "protected_keys":sorted(protected),"blocked_keys":blocked,"native":native}
    raw=canonical(data)
    if len(raw)>MAX_BYTES:
        raise ValueError("rule_replay_snapshot_budget")
    data=json.loads(raw)
    data["snapshot_sha256"]=digest(data)
    return data

def _validate_snapshot(snapshot):
    if (type(snapshot) is not dict or set(snapshot)!={"schema","engine","seed","rules","max_rounds",
            "protected_keys","blocked_keys","native","snapshot_sha256"}
            or snapshot.get("schema")!=SCHEMA or snapshot.get("engine") not in (ENGINE,LEGACY_ENGINE)):
        raise ValueError("rule_replay_snapshot_invalid")
    try:
        if (len(canonical(snapshot))>MAX_BYTES+128
                or snapshot.get("snapshot_sha256")!=digest({k:v for k,v in snapshot.items() if k!="snapshot_sha256"})):
            raise ValueError
    except (TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
        raise ValueError("rule_replay_snapshot_invalid") from None


def _compute(snapshot):
    _validate_snapshot(snapshot)
    if (type(snapshot["max_rounds"]) is not int or not 1<=snapshot["max_rounds"]<=16
            or type(snapshot["native"]) is not bool or type(snapshot["seed"]) is not dict or len(snapshot["seed"])>300):
        raise ValueError("rule_replay_settings_invalid")
    rules=ordered_rules(snapshot["rules"])
    if rules!=snapshot["rules"] or len(canonical(rules))>1048576:
        raise ValueError("rule_replay_revision_invalid")
    keys={k for r in rules for k in r["then"]}
    for name in ("protected_keys","blocked_keys"):
        items=snapshot[name]
        if type(items) is not list or any(type(x) is not str for x in items) or items!=sorted(set(items)):
            raise ValueError("rule_replay_key_policy_invalid")
    if not set(snapshot["blocked_keys"])<=keys:
        raise ValueError("rule_replay_blocked_keys_invalid")
    termination={} if snapshot["engine"]==ENGINE else None
    facts,trace,contested,held=guarded_rounds(snapshot["seed"],rules,snapshot["max_rounds"],
        set(snapshot["protected_keys"]),set(snapshot["blocked_keys"]).__contains__,None,termination=termination)
    return {"rule_set_projection":{"complete":True,"sha256":digest(rules),"count":len(rules)},
        "facts":facts,"trace":trace,"fired_rules":len(trace),
        "contradiction_guard":{"enabled":True,"contested_keys":contested,
            "all_rule_derivations_held":held,"automatic_winner":None},
        "rule_precedence":precedence_receipt(trace,contested,held),
        **({"reasoning_termination":termination} if termination is not None else {}),
        **({"counterexample_search":search(rules,facts,None)} if snapshot["native"] else {})}

def compute(snapshot):
    _validate_snapshot(snapshot)
    from services.fabric.msc_reasoning_deadline import active, compute_worker, checkpoint
    if not active():
        return _compute(snapshot)
    checkpoint()
    raw=canonical(snapshot)
    if len(raw)>MAX_BYTES+128:
        raise ValueError("rule_replay_snapshot_budget")
    result=json.loads(compute_worker(raw))
    checkpoint()
    return result

def verify(logical,expected_seed=None):
    snapshot=logical.get("rule_replay_snapshot") if type(logical) is dict else None
    _validate_snapshot(snapshot)
    if expected_seed is not None and canonical(expected_seed)!=canonical(snapshot["seed"]):
        raise ValueError("rule_replay_seed_mismatch")
    from services.fabric.msc_replay_cache import verified_outcome,publish_verified
    outcome=verified_outcome(snapshot,compute)
    if any(k not in logical or canonical(logical[k])!=canonical(v) for k,v in outcome.items()):
        raise ValueError("rule_replay_outcome_mismatch")
    publish_verified(snapshot,compute,outcome)
    return {"schema":SCHEMA,"engine":snapshot["engine"],"snapshot_sha256":snapshot["snapshot_sha256"],
            "seed_sha256":digest(snapshot["seed"]),"rule_revision_sha256":digest(snapshot["rules"]),
            "outcome_sha256":digest(outcome),"reproduced":True,"current_rule_store_read":False,
            "external_truth_verified":False,"grants_authority":False}

def verify_cycle_replay(cycle):
    from services.fabric.msc_identity_grounding import split_identity_claims, identity_key
    from services.fabric.msc_relationship_grounding import split_relationship_claims, relationship_key
    from services.fabric.msc_causal_guard import strip_claims, causal_key
    from services.fabric.msc_evidence_envelope import SAFETY_KEYS
    from services.fabric.msc_context_authority_boundary import strip_controls, control_key
    from services.fabric.msc_multi_goal_context import inspect as inspect_goals, filter_goal_metadata, GOAL_METADATA
    evidence=cycle["evidence"]
    obs,_=split_identity_claims(cycle["observations"])
    obs,_=split_relationship_claims(obs)
    obs,_=strip_claims(obs)
    obs=filter_goal_metadata(strip_controls(obs))
    if "native_evidence" in evidence.get("domain_adapter",{}):
        obs.pop("domain_request",None)
    multiple=inspect_goals(cycle["goal"],cycle["observations"],cycle["constraints"])["multiple_goals"]
    seed={**obs,**{x["key"]:x["value"] for x in evidence["declarations"]}}
    snapshot=cycle["logic"]["rule_replay_snapshot"]
    blocked=sorted({k for r in snapshot["rules"] for k in r["then"] if multiple or identity_key(k) or relationship_key(k) or causal_key(k) or control_key(k) or k in GOAL_METADATA})
    if (snapshot["native"] is not True or snapshot["max_rounds"]!=8 or snapshot["protected_keys"]!=sorted(set(seed)|SAFETY_KEYS)
            or snapshot["blocked_keys"]!=blocked):
        raise ValueError("rule_replay_native_policy_mismatch")
    expected=verify(cycle["logic"],seed)
    if expected!=evidence["rule_revision_replay"]:
        raise ValueError("rule_replay_receipt_stale")
    return expected
