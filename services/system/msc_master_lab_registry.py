"""PR37-042: Master-side approved Lab planning interface descriptors.

No Lab implementation, network discovery, sandbox administration or dispatch.
A local approval permits descriptor discovery only, not test execution.
"""
from dataclasses import dataclass
from types import MappingProxyType
import hashlib
import json
import os

LAB_REGISTRY_PATH = "/api/master/lab-interface-registry"
SCHEMA = "MSC-MASTER-LAB-INTERFACE-1.0"
APPROVAL_ENV = "MSC_MASTER_LAB_PLANNING_APPROVALS"


@dataclass(frozen=True, slots=True)
class Descriptor:
    capability_id: str
    revision: int
    purpose: str
    data_fields: tuple
    scenarios: tuple
    result_kind: str
    max_cases: int
    max_steps: int
    max_seconds: int


# Proposed future contracts only. Fixed local catalog, not a claim that a
# corresponding simulator exists or that the owner has approved it.
DESCRIPTORS = MappingProxyType({d.capability_id:d for d in (
    Descriptor("lab.synthetic-simulation",1,"synthetic_scenario_comparison",
               ("scenario","seed","cases"),("baseline_comparison","resource_budget"),"simulation_summary",100,1000,30),
    Descriptor("lab.invariant-check",1,"synthetic_invariant_validation",
               ("scenario","seed","cases"),("state_transition","boundary_rejection"),"invariant_summary",50,500,15),
)})


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_lab_approval_key")
        result[key] = value
    return result


def approved_descriptors(*, environ=None):
    env = os.environ if environ is None else environ
    raw = env.get(APPROVAL_ENV,"[]")
    if type(raw) is not str or len(raw)>4096:
        raise ValueError("invalid_lab_approval_policy")
    try:
        items = json.loads(raw,object_pairs_hook=_unique)
        if type(items) is not list or len(items)>len(DESCRIPTORS):
            raise ValueError()
        selected = {}
        for row in items:
            if type(row) is not dict or set(row)!={"capability_id","revision"}:
                raise ValueError()
            key = row["capability_id"]
            if (type(key) is not str or key not in DESCRIPTORS or key in selected
                    or type(row["revision"]) is not int or row["revision"]!=DESCRIPTORS[key].revision):
                raise ValueError()
            selected[key]=DESCRIPTORS[key]
        return MappingProxyType(selected)
    except (ValueError,TypeError,RecursionError,UnicodeError):
        raise ValueError("invalid_lab_approval_policy") from None


def descriptor_projection(d):
    return {"capability_id":d.capability_id,"revision":d.revision,"purpose":d.purpose,
            "data_fields":list(d.data_fields),"allowed_scenarios":list(d.scenarios),"result_kind":d.result_kind,
            "data_class":"synthetic_only","result_revision":1,"result_review_only":True,
            "budget_ceiling":{"cases":d.max_cases,"steps":d.max_steps,"seconds":d.max_seconds},
            "approval_scope":"planning_only","runtime_available":False,
            "dispatch_allowed":False,"sandbox_control_allowed":False}


def registry_revision(approved):
    data=[descriptor_projection(approved[key]) for key in sorted(approved)]
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def registry_report(*, environ=None):
    try:
        approved=approved_descriptors(environ=environ)
    except ValueError:
        return {"schema":SCHEMA,"status":"invalid_approval_policy","items":[],
                "registry_revision":None,"runtime_available":False,
                "availability_reason":"lab_runtime_not_implemented",
                "live_discovery_performed":False,"dispatch_allowed":False,
                "sandbox_control_allowed":False,"grants_authority":False}
    return {"schema":SCHEMA,"status":"planning_only" if approved else "no_approved_descriptors",
            "items":[descriptor_projection(approved[key]) for key in sorted(approved)],
            "registry_revision":registry_revision(approved),"runtime_available":False,
            "availability_reason":"lab_runtime_not_implemented",
            "live_discovery_performed":False,"dispatch_allowed":False,
            "sandbox_control_allowed":False,"grants_authority":False}
