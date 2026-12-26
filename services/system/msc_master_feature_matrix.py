"""PR37-025: declarative feature requirements and sampled readiness.

Configuration compatibility does not attest permission, remote exposure, or
peer trust. Only native Master feature declarations are evaluated.
"""
from dataclasses import dataclass
from types import MappingProxyType

SCHEMA = "MSC-MASTER-FEATURE-MATRIX-1.0"
FEATURE_PATH = "/api/master/feature-matrix"
DIRECT_MODES = frozenset({"secure-connector", "connector", "direct-https", "https-device-key"})
OVERLAY_MODES = frozenset({"tailscale", "tailnet"})
MODES = DIRECT_MODES | OVERLAY_MODES | {"disabled"}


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
                "complete_project_matrix": False, "host_acceptance_verified": False, "grants_authority": False}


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
