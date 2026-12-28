"""PR37-053: exact observed context inventory, not evidence authorization.

Legacy shared fabric retrieval is not tenant isolated. Hashes identify observed
projections, not authenticated source revisions. No missing origin is invented.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
import math
import re

SCHEMA="MSC-COGNITIVE-CONTEXT-MANIFEST-1.0"
_EXPLICIT=ContextVar("msc_explicit_reasoning_scope",default=False)
_CACHE_GRANT=ContextVar("msc_reasoning_cache_grant",default=None)
_DOMAIN_SCOPE=ContextVar("msc_native_domain_scope",default=(None,None))
_COMPLETED_REUSE=ContextVar("msc_completed_candidate_reuse",default=False)
_MAX_ROWS=320
_MAX_RECORD_BYTES=262144
_TOKEN=re.compile(r"[a-z0-9][a-z0-9_-]{1,63}",re.I)


@contextmanager
def bind_preflight(receipt,*,entrypoint=None):
    # Called by native HTTP adapters only, after their own preflight validation.
    explicit=(receipt.get("mode")=="explicit_scoped_envelope"
              and receipt.get("explicit_scope_grant_checked") is True)
    token=_EXPLICIT.set(explicit)
    grant=_CACHE_GRANT.set(receipt.get("cache_grant_binding") if explicit else None)
    domain=_DOMAIN_SCOPE.set((entrypoint,receipt.get("domain_grant_binding")) if explicit else (None,None))
    reuse=_COMPLETED_REUSE.set(explicit and receipt.get("reuse_completed_candidate") is True)
    try:
        yield
    finally:
        _COMPLETED_REUSE.reset(reuse)
        _DOMAIN_SCOPE.reset(domain)
        _CACHE_GRANT.reset(grant)
        _EXPLICIT.reset(token)


def completed_reuse_requested():
    return _COMPLETED_REUSE.get()


def current_domain_scope():
    return _DOMAIN_SCOPE.get()


def current_cache_grant():
    from services.fabric.msc_reasoning_request import grant_binding
    pin=_CACHE_GRANT.get()
    return pin if pin is not None and pin==grant_binding() and explicit_scope() else None


def explicit_scope():
    return _EXPLICIT.get()


class ContextHold(ValueError):
    def __init__(self,gaps):
        self.gaps=tuple(sorted(set(gaps)))
        super().__init__("reasoning_context_incomplete")

    def receipt(self):
        return {"ok":False,"error":"reasoning_context_incomplete","gaps":list(self.gaps),
                "candidate_completed":False,"final_conclusion_verified":False,
                "external_execution_allowed":False,"grants_authority":False,
                "prior_internal_effects_possible":True,"automatic_retry_allowed":False}


def require_sources(memory,world,observations):
    if not explicit_scope():
        return
    gaps=[]
    if memory is None: gaps.append("memory_source_unavailable")
    if world is None: gaps.append("world_source_unavailable")
    if not observations: gaps.append("caller_observations_missing")
    if gaps: raise ContextHold(gaps)


def digest(value):
    raw=json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
    if len(raw)>_MAX_RECORD_BYTES:
        raise ValueError("context_projection_budget")
    return hashlib.sha256(raw).hexdigest()


def _label(value):
    return value if type(value) is str and 0<len(value)<=256 else None


def _score(value):
    try:
        return value if type(value) in (int,float) and math.isfinite(value) else None
    except OverflowError:
        return None


def _tokens(value):
    return set(m.group(0).lower() for m in _TOKEN.finditer(value))


def _metadata(value,key,lane):
    field=value.get(key)
    if field is None:
        return {}
    if type(field) is not dict:
        raise ContextHold([lane+"_metadata_invalid"])
    return field


def build_manifest(*,goal,constraints,observations,memory,world,reasoning,logical,
                   memory_available,world_available,run_id):
    if type(goal) is not str or type(constraints) is not list or any(type(x) is not str for x in constraints):
        raise ContextHold(["request_projection_invalid"])
    for lane,value in (("observation",observations),("memory",memory),("world",world),
                       ("association",reasoning),("logic",logical)):
        if type(value) is not dict:
            raise ContextHold([lane+"_projection_invalid"])
    rows=[]
    gaps=set()
    explicit=explicit_scope()
    query=_tokens(goal+" "+" ".join(constraints))
    grant={"scope_admission_checked":explicit,"source_grant_verified":False,
           "project_isolation_verified":False,"scope":"legacy-shared"}

    def add(lane,ref,value,origin=None,revision=None,freshness="unknown",relevance=None,source_ref=None):
        if len(rows)>=_MAX_ROWS:
            raise ContextHold(["context_manifest_row_budget"])
        try:
            fingerprint=digest(value)
        except (TypeError,ValueError,UnicodeError,RecursionError,OverflowError):
            fingerprint=None
            gaps.add(lane+"_projection_unavailable")
        if ref is None: gaps.add(lane+"_reference_missing")
        if origin is None: gaps.add(lane+"_origin_missing")
        if revision is None: gaps.add(lane+"_revision_unverified")
        rows.append({"lane":lane,"reference":ref,"origin":origin,"revision":revision,
                     "observed_projection_sha256":fingerprint,"source_reference_sha256":digest(source_ref) if source_ref is not None else None,
                     "freshness":freshness,
                     "relevance":relevance or {"kind":"unverified"},
                     "authorization":dict(grant)})

    add("objective","goal",goal,"caller_request",None,"current_request",{"kind":"required"})
    for i,value in enumerate(constraints):
        add("constraint",str(i),value,"caller_request",None,"current_request",{"kind":"required"})
    for key,value in observations.items():
        add("observation",key,value,"caller_report",None,"current_request_unverified",{"kind":"supplied"})
    if not observations: gaps.add("caller_observations_missing")
    if not memory_available or memory.get("ok") is not True:
        gaps.add("memory_source_unavailable")
    items=memory.get("items",[])
    if type(items) is not list or len(items)>10:
        raise ContextHold(["memory_projection_invalid"])
    if not items: gaps.add("memory_evidence_missing")
    for selection in (memory.get("semantic_selection"),reasoning.get("semantic_selection")):
        if type(selection) is dict and selection.get("scan_truncated") is True:
            gaps.add("semantic_scan_incomplete")
    if type(memory.get("count")) is not int or memory["count"]!=len(items):
        raise ContextHold(["memory_count_mismatch"])
    for item in items:
        if type(item) is not dict: raise ContextHold(["memory_projection_invalid"])
        origin=_label(item.get("source_kind"))
        ref=_label(item.get("source_ref"))
        if origin is None or ref is None:
            gaps.add("memory_origin_missing")
        # updated_at changes during recall; it is not a content revision.
        add("memory",_label(item.get("memory_id")),item,origin if ref else None,None,"unknown",
            {"kind":"objective_content_score" if item.get("semantic_selection") else "native_retrieval_score","score":_score(item.get("retrieval_score"))},source_ref=ref)
    snapshot=world.get("snapshot")
    rev=snapshot.get("revision") if type(snapshot) is dict else None
    revision={"kind":"world_snapshot","value":rev} if type(rev) is int and rev>=0 else None
    if not world_available or revision is None:
        gaps.add("world_source_unavailable")
    entities=world.get("relevant_entities",[])
    relations=world.get("relevant_relations",[])
    if type(entities) is not list or len(entities)>10 or type(relations) is not list or len(relations)>24:
        raise ContextHold(["world_projection_invalid"])
    if not entities: gaps.add("world_evidence_missing")
    if _metadata(world,"relationship_grounding","world").get("candidate_edges_held"):
        gaps.add("world_relationship_acceptance_unverified")
    add("world_summary","summary",world.get("summary"),"world_model" if world_available else None,
        revision,"historical",{"kind":"aggregate_context"})
    for item in entities:
        if type(item) is not dict: raise ContextHold(["world_projection_invalid"])
        fresh=_metadata(item,"freshness","world_entity").get("current_evidence_eligible") is True
        timing=_metadata(item,"temporal","world_entity")
        if timing.get("current_context_eligible") is False:
            fresh=False
        if not fresh: gaps.add("world_evidence_stale")
        if timing.get("status")!="declared_current": gaps.add("world_effective_time_unverified")
        origin=_label(item.get("source_kind")) if _label(item.get("source_ref")) else None
        add("world_entity",_label(item.get("entity_id")),item,origin,revision,
            "current_eligible" if fresh else "stale_or_unknown",
            {"kind":"lexical_overlap","count":len(query & _tokens(str(item.get("name",""))))},
            source_ref=_label(item.get("source_ref")))
        rows[-1]["temporal"]={k:timing.get(k) for k in ("status","effective_at","observed_at","received_at","observation_revision","source_time_verified")}
    for item in relations:
        if type(item) is not dict: raise ContextHold(["world_projection_invalid"])
        fresh=_metadata(item,"freshness","world_relation").get("current_evidence_eligible") is True
        if not fresh: gaps.add("world_evidence_stale")
        parts=[_label(item.get(k)) for k in ("source_id","predicate","target_id")]
        ref=digest(parts) if all(parts) else None
        add("world_relation",ref,item,None,revision,"current_eligible" if fresh else "stale_or_unknown",
            {"kind":"selected_entity_relation"})
    associations=reasoning.get("associations",[])
    if type(associations) is not list or len(associations)>10:
        raise ContextHold(["association_projection_invalid"])
    for item in associations:
        if type(item) is not dict: raise ContextHold(["association_projection_invalid"])
        add("association",_label(item.get("memory_id")),item,None,None,"unknown",
            {"kind":"native_overlap","count":item.get("overlap") if type(item.get("overlap")) is int else None})
    evaluation=_label(logical.get("evaluation_id"))
    ruleset=logical.get("rule_set_projection")
    rule_digest_ok=(type(ruleset) is dict and ruleset.get("complete") is True
                    and type(ruleset.get("sha256")) is str and re.fullmatch(r"[0-9a-f]{64}",ruleset["sha256"]) is not None)
    if evaluation is None or not rule_digest_ok:
        gaps.add("logic_source_unavailable")
    add("logic_evaluation",evaluation,ruleset,"logic_fabric" if evaluation else None,
        {"kind":"observed_rule_set_digest","value":ruleset.get("sha256")}
        if rule_digest_ok else None,
        "evaluated_this_run",{"kind":"rule_evaluation"})
    # All declared source lanes are required for explicit scoped requests.
    # A source-level grant is still unverified even when admission succeeded.
    required={"memory_source_unavailable","memory_evidence_missing","memory_origin_missing",
              "world_source_unavailable","world_evidence_missing","world_evidence_stale",
              "world_entity_origin_missing","logic_source_unavailable","caller_observations_missing"}
    required |= {g for g in gaps if g.endswith("_projection_unavailable") or g.endswith("_reference_missing")}
    if explicit and (required & gaps):
        raise ContextHold(required & gaps)
    return {"schema":SCHEMA,"run_id":run_id,"scope":"legacy-shared","items":rows,
            "gaps":sorted(gaps),"status":"context_gaps" if gaps else "observed_projection_only",
            "scope_admission_checked":explicit,"source_grants_verified":False,
            "cross_store_atomic":False,"complete_evidence_verified":False,
            "grants_authority":False,"final_conclusion_verified":False}
