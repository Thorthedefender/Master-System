"""PR37-007: immutable operational capability descriptors.

Separate native call contracts from UI inventory and user-created skill
references. A descriptor is evidence, never a permission or scheduling grant.
There is deliberately no activation API or autonomous scheduler.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from types import MappingProxyType
import re

from services.system.msc_master_ownership import ENTRYPOINTS, STORES

SCHEMA = "MSC-MASTER-CAPABILITY-CATALOG-1.0"
CATALOG_PATH = "/api/master/capability-catalog"
_ID = re.compile(r"[a-z][a-z0-9.-]{0,79}\Z")
_ROUTE = re.compile(r"/api/(?:[a-zA-Z0-9][a-zA-Z0-9._-]*/)*[a-zA-Z0-9][a-zA-Z0-9._-]*\Z")
_REQUIREMENT = re.compile(r"[a-z][a-z0-9_]{0,79}\Z")


@dataclass(frozen=True, slots=True)
class Capability:
    capability_id: str
    revision: int
    method: str
    route: str
    minimum_layer: int
    prerequisites: tuple[str, ...]
    permission_requirement: str
    lifecycle: str = "active"


@dataclass(frozen=True, slots=True, init=False)
class CapabilityRegistry:
    by_id: Mapping[str, Capability]
    by_route: Mapping[tuple[str, str], Capability]

    def __init__(self, descriptors):
        by_id, by_route = {}, {}
        known = {name for stores in STORES.values() for name in stores}
        for descriptor in descriptors:
            if (type(descriptor) is not Capability
                    or type(descriptor.capability_id) is not str or not _ID.fullmatch(descriptor.capability_id)
                    or type(descriptor.revision) is not int or descriptor.revision != 1
                    or type(descriptor.method) is not str or descriptor.method not in {"GET", "POST"}
                    or type(descriptor.route) is not str or len(descriptor.route) > 240
                    or not _ROUTE.fullmatch(descriptor.route)
                    or type(descriptor.minimum_layer) is not int
                    or not 0 <= descriptor.minimum_layer < len(ENTRYPOINTS)
                    or type(descriptor.lifecycle) is not str or descriptor.lifecycle not in {"active", "retired"}
                    or type(descriptor.permission_requirement) is not str
                    or not _REQUIREMENT.fullmatch(descriptor.permission_requirement)):
                raise ValueError("invalid_capability_descriptor")
            key = (descriptor.method, descriptor.route)
            if descriptor.capability_id in by_id or key in by_route:
                raise ValueError("duplicate_capability")
            available = {name for owner in ENTRYPOINTS[:descriptor.minimum_layer + 1] for name in STORES[owner]}
            if (type(descriptor.prerequisites) is not tuple
                    or any(type(name) is not str for name in descriptor.prerequisites)
                    or len(set(descriptor.prerequisites)) != len(descriptor.prerequisites)
                    or not set(descriptor.prerequisites) <= known & available):
                raise ValueError("invalid_capability_prerequisite")
            by_id[descriptor.capability_id] = descriptor
            by_route[key] = descriptor
        object.__setattr__(self, "by_id", MappingProxyType(by_id))
        object.__setattr__(self, "by_route", MappingProxyType(by_route))

    def resolve(self, capability_id, entrypoint, *, revision=1):
        if entrypoint not in ENTRYPOINTS:
            raise ValueError("unknown_master_entrypoint")
        descriptor = self.by_id.get(capability_id) if type(capability_id) is str else None
        if descriptor is None:
            raise ValueError("unknown_capability")
        if type(revision) is not int or revision != descriptor.revision:
            raise ValueError("unsupported_capability_revision")
        if descriptor.lifecycle != "active":
            raise ValueError("retired_capability")
        if ENTRYPOINTS.index(entrypoint) < descriptor.minimum_layer:
            raise ValueError("capability_not_wired")
        return descriptor

    def for_route(self, method, route, entrypoint):
        descriptor = self.by_route.get((method, route))
        if descriptor is None:
            raise ValueError("unknown_capability")
        return self.resolve(descriptor.capability_id, entrypoint)

    def reference_evidence(self, ref):
        # Skill refs are untrusted text, not dispatch keys. Legacy freeform
        # refs remain stored as evidence but are never implicitly resolved.
        descriptor = self.by_id.get(ref) if type(ref) is str else None
        status = ("unbound" if ref is None else "unknown" if descriptor is None
                  else descriptor.lifecycle)
        return {"status": status, "revision": descriptor.revision if descriptor else None,
                "profile_verified": False, "permission_verified": False,
                "scheduling_allowed": False, "invocation_allowed": False}

    def report(self, entrypoint):
        if entrypoint not in ENTRYPOINTS:
            raise ValueError("unknown_master_entrypoint")
        layer = ENTRYPOINTS.index(entrypoint)
        return {"schema": SCHEMA, "entrypoint": entrypoint, "catalog_revision": 1,
                "items": [{**asdict(item), "wired_in_profile": layer >= item.minimum_layer,
                           "scheduling_allowed": False, "permission_verified": False}
                          for item in self.by_id.values()],
                "complete_project_catalog": False, "grants_authority": False}


_CORE = ("cognitive-cycles.sqlite3", "cognitive-fabric.sqlite3", "logic-fabric.sqlite3",
         "memory-fabric.sqlite3", "world-model.sqlite3")
REGISTRY = CapabilityRegistry((
    Capability("master.component-contracts", 1, "GET", "/api/master/component-contracts", 0, (), "existing_inspection_boundary"),
    Capability("master.feature-matrix", 1, "GET", "/api/master/feature-matrix", 0, (), "existing_inspection_boundary"),
    Capability("master.configuration-rollout", 1, "GET", "/api/master/configuration-rollout", 0, ("master.db",), "existing_inspection_boundary"),
    Capability("master.configuration-provenance", 1, "GET", "/api/master/configuration-provenance", 0, (), "existing_inspection_boundary"),
    Capability("master.health", 1, "GET", "/api/health", 0, ("master.db",), "existing_health_boundary"),
    Capability("master.runtime-contract", 1, "GET", "/api/master/runtime-contract", 0, (), "existing_inspection_boundary"),
    Capability("master.component-inventory", 1, "GET", "/api/master/component-inventory", 0, (), "existing_inspection_boundary"),
    Capability("master.architecture-acceptance", 1, "GET", "/api/master/architecture-acceptance", 0, (), "existing_inspection_boundary"),
    Capability("master.pr36-integration-map", 1, "GET", "/api/master/pr36-integration-map", 0, (), "existing_inspection_boundary"),
    Capability("master.operational-coverage", 1, "GET", "/api/master/operational-coverage", 0, (), "existing_inspection_boundary"),
    Capability("master.lab-interface-registry", 1, "GET", "/api/master/lab-interface-registry", 0, (), "planning_discovery_only"),
    Capability("master.topology", 1, "GET", "/api/master/topology", 0, (), "existing_inspection_boundary"),
    Capability("brain.state", 1, "GET", "/api/brain/state", 1, _CORE, "existing_native_read_boundary"),
    Capability("brain.cycle", 1, "POST", "/api/brain/cycle", 1, _CORE, "native_candidate_only_no_external_execution"),
    Capability("brain.feedback", 1, "POST", "/api/brain/feedback", 1, _CORE, "native_feedback_boundary_no_external_execution"),
    Capability("world.subscription", 1, "GET", "/api/world/subscription", 1, ("world-model.sqlite3",), "existing_native_read_boundary"),
    Capability("world.subscription-advance", 1, "POST", "/api/world/subscription/advance", 1, ("world-model.sqlite3",), "existing_native_write_boundary"),
    Capability("world.reconciliation", 1, "GET", "/api/world/reconciliation", 1, ("world-model.sqlite3",), "existing_native_read_boundary"),
    Capability("world.state", 1, "GET", "/api/world/state", 1, ("world-model.sqlite3",), "existing_native_read_boundary"),
    Capability("world.observe", 1, "POST", "/api/world/observe", 1, ("world-model.sqlite3",), "existing_native_write_boundary"),
    Capability("world.relate", 1, "POST", "/api/world/relate", 1, ("world-model.sqlite3",), "existing_native_write_boundary"),
    Capability("world.predict", 1, "POST", "/api/world/predict", 1, ("world-model.sqlite3",), "existing_native_write_boundary"),
    Capability("world.resolve", 1, "POST", "/api/world/resolve", 1, ("world-model.sqlite3", "memory-fabric.sqlite3", "cognitive-fabric.sqlite3"), "existing_native_write_boundary"),
    Capability("master.runs", 1, "POST", "/api/master/runs", 0, (), "execution_disabled", "retired"),
))
