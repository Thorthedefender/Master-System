"""PR37-096: native retained-source revalidation for live candidate reuse."""
import hashlib
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_context_manifest import ContextHold
from services.fabric.msc_context_relevance import scope_allowed,overlap
from services.fabric.msc_rule_precedence import ordered_rules
from services.fabric.msc_reasoning_deadline import checkpoint

SCHEMA="MSC-NATIVE-SOURCE-DEPENDENCIES-1.0"

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def index(*,goal,memory,world,reasoning,logical):
    dependencies=[]
    for lane,items,field in (("memory",memory["items"],"memory_id"),
                             ("world",world["relevant_entities"],"entity_id"),
                             ("association",reasoning["associations"],"memory_id")):
        if type(items) is not list or len(items)>10:
            raise ValueError("native_source_dependency_budget")
        seen=set()
        for item in items:
            ref=item[field]
            if type(ref) is not str or not ref or len(ref)>256 or ref in seen:
                raise ValueError("native_source_dependency_invalid")
            seen.add(ref)
            dependencies.append({"lane":lane,"reference":ref,"projection_sha256":digest(item)})
    snapshot=world.get("snapshot")
    revision=snapshot.get("revision") if type(snapshot) is dict else None
    return {"schema":SCHEMA,"objective_sha256":digest(goal),
        "dependencies":dependencies,"world_revision":revision,
        "rule_revision":logical["rule_set_projection"]["sha256"],
        "external_source_grants_verified":False,"cross_store_atomic":False,
        "historical_receipt_confers_current_access":False,"grants_authority":False}

def validate_current(engine,*,goal,memory,world,reasoning,logical,domain=None):
    """Recheck native admission and exact revisions. No new source reads outside
    the original retained native IDs (except the already bounded world snapshot).
    """
    checkpoint()
    try:
        if getattr(engine,"db_path",None) is not None:
            from contextlib import closing
            from services.fabric import msc_source_withdrawal as withdrawal
            receipt=withdrawal.manifest(index(goal=goal,memory=memory,world=world,reasoning=reasoning,logical=logical),domain)
            with closing(engine._connect()) as con:
                con.execute("BEGIN")
                withdrawal.require_keys(con,receipt["source_keys"])
        if memory["items"] and (engine.memory is None or not engine.memory.recheck_context_records(goal,memory["items"])):
            raise ContextHold(["retained_memory_withdrawn_or_revised"])
        if reasoning["associations"] and not engine.fabric.recheck_context_associations(goal,reasoning["associations"]):
            raise ContextHold(["retained_association_withdrawn_or_revised"])
        snapshot=world.get("snapshot")
        if snapshot is not None:
            if engine.world is None:
                raise ContextHold(["retained_world_unavailable"])
            current=engine.world.state(limit=100)
            if current["snapshot"]["revision"]!=snapshot["revision"]:
                raise ContextHold(["retained_world_revision_changed"])
            actual={e["entity_id"]:e for e in current["entities"]}
            for old in world["relevant_entities"]:
                new=actual.get(old["entity_id"])
                if (new is None or not scope_allowed(new) or not overlap(goal,new)
                        or new.get("freshness",{}).get("current_evidence_eligible") is not True
                        or new.get("temporal",{}).get("current_context_eligible") is False
                        or canonical({k:v for k,v in old.items() if k not in ("freshness","temporal")})
                        !=canonical({k:v for k,v in new.items() if k not in ("freshness","temporal")})):
                    raise ContextHold(["retained_world_withdrawn_or_stale"])
        elif world["relevant_entities"]:
            raise ContextHold(["retained_world_revision_unavailable"])
        if digest(ordered_rules(engine.logic.rules()))!=logical["rule_set_projection"]["sha256"]:
            raise ContextHold(["retained_rule_revision_changed"])
        # Re-read the durable fence after native reads, using a fresh snapshot.
        if getattr(engine,"db_path",None) is not None:
            with closing(engine._connect()) as con:
                con.execute("BEGIN")
                withdrawal.require_keys(con,receipt["source_keys"])
    except ContextHold:
        raise
    except Exception as exc:
        raise ContextHold(["native_source_revalidation_unavailable"]) from exc
    checkpoint()

def cycle_args(cycle):
    return {"goal":cycle["goal"],"memory":cycle["memory_recall"],"world":cycle["world_context"],
        "reasoning":cycle["associative_reasoning"],"logical":cycle["logic"]}

def verify_current_cycle(engine,cycle,*,require_registered=True):
    args=cycle_args(cycle)
    if canonical(index(**args))!=canonical(cycle["evidence"]["source_dependencies"]):
        raise ContextHold(["native_source_dependency_receipt_mismatch"])
    domain=cycle["evidence"].get("domain_adapter",{})
    validate_current(engine,**args,domain=domain)
    registry=cycle["evidence"].get("source_dependency_registry")
    if getattr(engine,"db_path",None) is not None:
        from contextlib import closing
        from services.fabric import msc_source_withdrawal as withdrawal
        old=withdrawal.manifest(index(**args));new=withdrawal.manifest(index(**args),domain)
        if registry is not None and registry not in (old,new):
            raise ContextHold(["native_source_reverse_index_changed"])
        if require_registered:
            with closing(engine._connect()) as con:
                con.execute("BEGIN")
                withdrawal.verify_cycle_registry(con,cycle["cycle_id"],index(**args),domain,registry)
    # Historical domain receipts do not carry current authority. Revalidate
    # the exact separate grant and source metadata at every disposition,
    # including executive disposition and later plan review.
    domain=cycle["evidence"].get("domain_adapter",{})
    if "native_evidence" in domain:
        from services.fabric.msc_context_manifest import current_domain_scope,explicit_scope,current_cache_grant
        from services.fabric.msc_native_domain_metadata import read
        entrypoint,pin=current_domain_scope()
        if current_cache_grant() is None:
            raise ContextHold(["native_domain_current_reasoning_grant_required"])
        if canonical(read(cycle["observations"],explicit_scope(),engine.db_path.parent,entrypoint,pin))!=canonical(domain):
            raise ContextHold(["native_domain_evidence_changed"])
        with closing(engine._connect()) as con:
            con.execute("BEGIN")
            withdrawal.require_keys(con,new["source_keys"])
    checkpoint()
