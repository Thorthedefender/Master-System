"""PR37-008: strict version negotiation for the existing cognitive HTTP lane.

Legacy unversioned calls retain their existing adapter, but explicit
incompatible contracts never fall back. Negotiation is not authorization.
"""
from __future__ import annotations

from types import MappingProxyType

from services.system.msc_master_capabilities import REGISTRY
from services.system.msc_master_ownership import ENTRYPOINTS
from services.system.msc_component_contracts import CONTRACTS, validate_explicit_request

SCHEMA = "MSC-MASTER-COMPATIBILITY-1.0"
COMPATIBILITY_PATH = "/api/master/compatibility"
ADAPTERS = MappingProxyType({"brain.cycle": "native-brain-cycle-v1", "brain.feedback": "native-brain-feedback-v1"})
ROUTES = frozenset({"/api/brain/cycle", "/api/brain/feedback"})
# Concrete adapter implementations must be explicitly reviewed for a new revision.
ADAPTER_CONTRACT_REVISIONS=MappingProxyType({"brain.cycle":1,"brain.feedback":1})


class CompatibilityError(ValueError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason

    def receipt(self):
        return {"ok": False, "schema": SCHEMA, "error": "incompatible_contract",
                "reason": self.reason, "dispatch_performed": False, "grants_authority": False}


def _adapter_matches(descriptor):
    contract=CONTRACTS.get(descriptor.capability_id)
    return (descriptor.capability_id in ADAPTERS and contract is not None
            and descriptor.revision==contract.revision==ADAPTER_CONTRACT_REVISIONS.get(descriptor.capability_id))


def compatibility_report(entrypoint):
    if type(entrypoint) is not str or entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    items = []
    for capability_id, adapter in ADAPTERS.items():
        try:
            descriptor = REGISTRY.resolve(capability_id, entrypoint)
        except ValueError:
            continue
        matched=_adapter_matches(descriptor)
        item={"capability_id": capability_id, "route": descriptor.route,
              "accepted_revisions": [descriptor.revision] if matched else [], "adapter": adapter,
              "legacy_unversioned_supported": matched and descriptor.revision==1,
              "explicit_revision_required_for_metadata": True}
        if not matched:
            item.update(status="held",reason="contract_adapter_revision_drift")
        items.append(item)
    return {"schema": SCHEMA, "entrypoint": entrypoint, "items": items,
            "complete_project_matrix": False, "grants_authority": False,
            "negotiation_is_not_authorization": True, "automatic_mutation_retry": False}


def negotiate(route, entrypoint, body):
    if type(body) is not dict or type(route) is not str or route not in ROUTES:
        raise CompatibilityError("unsupported_contract_route_or_body")
    if type(entrypoint) is not str or entrypoint not in ENTRYPOINTS:
        raise CompatibilityError("unknown_master_entrypoint")
    try:
        descriptor = REGISTRY.for_route("POST", route, entrypoint)
    except ValueError as exc:
        raise CompatibilityError(str(exc)) from exc
    if not _adapter_matches(descriptor):
        raise CompatibilityError("contract_adapter_revision_drift")
    explicit = "contract_revision" in body
    if not explicit and ("capability_id" in body or "adapter_revision" in body):
        raise CompatibilityError("explicit_revision_required")
    revision = body.get("contract_revision", 1)
    if "capability_id" in body and body["capability_id"] != descriptor.capability_id:
        raise CompatibilityError("capability_route_mismatch")
    if type(revision) is not int or revision != descriptor.revision:
        raise CompatibilityError("unsupported_contract_revision")
    adapter = ADAPTERS[descriptor.capability_id]
    if "adapter_revision" in body and body["adapter_revision"] != adapter:
        raise CompatibilityError("unsupported_adapter_revision")
    validate_explicit_request(descriptor.capability_id, body)
    return {"schema": SCHEMA, "capability_id": descriptor.capability_id,
            "contract_revision": revision, "adapter_revision": adapter,
            "mode": "explicit" if explicit else "legacy_unversioned",
            "grants_authority": False, "authorization_verified": False}
