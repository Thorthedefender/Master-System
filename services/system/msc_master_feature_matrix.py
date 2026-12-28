"""PR37-025: declarative feature requirements and sampled readiness.

Configuration compatibility does not attest permission, remote exposure, or
peer trust. Only native Master feature declarations are evaluated.
"""
from dataclasses import dataclass
import json
from pathlib import Path
from types import MappingProxyType

SCHEMA = "MSC-MASTER-FEATURE-MATRIX-1.0"
FEATURE_PATH = "/api/master/feature-matrix"
DIRECT_MODES = frozenset({"secure-connector", "connector", "direct-https", "https-device-key"})
OVERLAY_MODES = frozenset({"tailscale", "tailnet"})
MODES = DIRECT_MODES | OVERLAY_MODES | {"disabled"}


# Fixed source declarations, never the financial or medical stores. This
# review is descriptive and is not a tool registry, a grant, or a consent
# resolver. No runtime handlers or user data are consulted.
_RESTRICTED = MappingProxyType({
    "financial": ("implemented_guarded", "person_scoped_financial_facts"),
    "medical": ("implemented", "person_scoped_private_health"),
})
_MAX_CONTRACT_BYTES = 16384


def _read_restricted_contract(surface):
    path = (Path(__file__).resolve().parents[2] / "apps" / "master-system" /
            "route-contracts" / (surface + "-route.json"))
    with path.open("rb") as handle:
        return handle.read(_MAX_CONTRACT_BYTES + 1)


def _unique_contract_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_source_contract_key")
        result[key] = value
    return result


def _restricted_declaration(surface):
    expected_status, expected_scope = _RESTRICTED[surface]
    try:
        raw = _read_restricted_contract(surface)
    except OSError:
        return "unavailable"
    if type(raw) is not bytes or not 1 <= len(raw) <= _MAX_CONTRACT_BYTES:
        return "held"
    try:
        source = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_contract_keys)
        if (type(source) is not dict or source.get("schema_version") != "1.0.0"
                or source.get("visibility") != "private_owner_developer_only"
                or source.get("public_facing") is not False
                or source.get("scope") != expected_scope
                or (surface == "medical" and source.get("classification") != "MY_EYES_ONLY")):
            return "held"
        if source.get("status") == "placeholder":
            return "unavailable"
        return "declared_private" if source.get("status") == expected_status else "held"
    except (ValueError, UnicodeError, RecursionError):
        return "held"


def restricted_surface_review():
    rows = []
    for surface in _RESTRICTED:
        rows.append({"surface": surface, "declaration_state": _restricted_declaration(surface),
                     "purpose": "restricted_person_scoped_owner_review",
                     "consent_required": True, "consent_verified": False,
                     "permission_verified": False, "generic_tool_available": False,
                     "native_runtime_verified": False})
    return {"schema": "MSC-RESTRICTED-SURFACE-REVIEW-1.0",
            "scope": "fixed_source_declaration_only", "surfaces": rows,
            "records_accessed": False, "grants_authority": False}


@dataclass(frozen=True)
class Feature:
    key: str
    requires: tuple = ()
    excludes: tuple = ()
    peers: tuple = ()


class FeatureMatrix:
    def __init__(self, features):
        features = tuple(features)
        graph = {f.key: f for f in features}
        if len(graph) != len(features):
            raise ValueError("duplicate_feature")
        for f in features:
            if not set(f.requires + f.excludes) <= graph.keys() or f.key in f.excludes:
                raise ValueError("invalid_feature_reference")
            if set(f.requires) & set(f.excludes):
                raise ValueError("contradictory_feature_definition")
        visiting, done = set(), set()
        def visit(key):
            if key in visiting:
                raise ValueError("circular_feature_dependency")
            if key not in done:
                visiting.add(key)
                for dep in graph[key].requires:
                    visit(dep)
                visiting.remove(key)
                done.add(key)
        for key in graph:
            visit(key)
        self.graph = MappingProxyType(graph)

    def conflicts(self, enabled):
        enabled = frozenset(enabled)
        if not enabled <= self.graph.keys():
            raise ValueError("unknown_feature")
        return [{"feature": key, "missing": sorted(set(self.graph[key].requires)-enabled),
                 "conflicts": sorted(set(self.graph[key].excludes)&enabled)}
                for key in sorted(enabled)
                if set(self.graph[key].requires)-enabled or set(self.graph[key].excludes)&enabled]

    def report(self, enabled, boot, inventory):
        enabled = frozenset(enabled)
        conflicts = self.conflicts(enabled)
        blocked = {r["feature"] for r in conflicts}
        # A diagnostic must not describe a dependent as ready when one of
        # its declared prerequisites is incompatible. The validated graph is
        # acyclic; this fixed-point scan never changes config or admission.
        while True:
            inherited = {key for key in enabled
                         if set(self.graph[key].requires) & blocked}
            if inherited <= blocked:
                break
            blocked.update(inherited)
        peers = {r["id"]: r for r in inventory.get("components", []) if r.get("kind") == "native_service"}
        rows = []
        for key, feature in self.graph.items():
            concerns = [p for p in feature.peers if
                        peers.get(p, {}).get("reachability") != "reachable" or
                        peers.get(p, {}).get("health") != "healthy"]
            status = ("disabled" if key not in enabled else "incompatible" if key in blocked
                      else "local_boot_unverified" if not boot.get("local_mutation_boot_gate_open")
                      else "dependency_unverified" if concerns else "declared_dependencies_observed")
            rows.append({"feature": key, "enabled": key in enabled, "requires": list(feature.requires),
                         "excludes": list(feature.excludes), "peer_concerns": concerns, "readiness": status,
                         "permission_verified": False})
        return {"schema": SCHEMA, "features": rows, "conflicts": conflicts,
                "complete_project_matrix": False, "host_acceptance_verified": False, "grants_authority": False,
                "restricted_surface_review": restricted_surface_review()}


MATRIX = FeatureMatrix((
    Feature("connector_configured", peers=("msc-secure-connector",)),
    Feature("connector_credentials"),
    Feature("connector_admin_guard", ("connector_configured", "connector_credentials"), peers=("msc-secure-connector",)),
    Feature("person_auth_guard", ("connector_configured", "connector_credentials"), peers=("msc-secure-connector",)),
    Feature("direct_remote", excludes=("overlay_remote",)),
    Feature("overlay_remote", excludes=("direct_remote",)),
    Feature("public_remote", ("direct_remote", "connector_admin_guard", "person_auth_guard"),
            ("overlay_remote",), ("msc-secure-connector",)),
    Feature("ingest_proxy", peers=("msc-ingest-node",)),
    Feature("sandbox_proxy", peers=("msc-receipt-sandbox",)),
))


def enabled_features(values):
    mode = values.get("MSC_REMOTE_ACCESS_MODE", "disabled")
    flags = {
        "connector_configured": bool(values.get("MSC_CONNECTOR_INTERNAL_URL")),
        "connector_credentials": bool(values.get("MSC_CONNECTOR_INTERNAL_TOKEN", "").strip()),
        "connector_admin_guard": values.get("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False),
        "person_auth_guard": values.get("MSC_REQUIRE_PERSON_AUTH", False),
        "direct_remote": mode in DIRECT_MODES, "overlay_remote": mode in OVERLAY_MODES,
        "public_remote": values.get("MSC_REMOTE_PUBLIC", False),
        "ingest_proxy": bool(values.get("MASTER_INGEST_URL")),
        "sandbox_proxy": bool(values.get("MASTER_SANDBOX_URL")),
    }
    return frozenset(key for key, flag in flags.items() if flag)
