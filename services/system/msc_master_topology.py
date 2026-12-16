"""PR37-006: evidence-aware, bounded dependency and impact graph.

Edges are native runtime or repository deployment declarations, not observed
network flows. Unknown health never establishes readiness or authorizes repair.
"""
from __future__ import annotations

from collections import deque

from services.system.msc_master_ownership import ENTRYPOINTS
from services.system.msc_master_inventory import component_inventory

SCHEMA = "MSC-MASTER-TOPOLOGY-1.0"
TOPOLOGY_PATH = "/api/master/topology"
MAX_NODES = 128
MAX_EDGES = 256


def dependency_graph(rows, edges):
    if len(rows) > MAX_NODES or len(edges) > MAX_EDGES:
        raise ValueError("topology_bounds_exceeded")
    nodes = {row["id"]: dict(row) for row in rows}
    if len(nodes) != len(rows):
        raise ValueError("duplicate_topology_node")
    forward = {key: set() for key in nodes}
    reverse = {key: set() for key in nodes}
    for edge in edges:
        for key in (edge["dependent"], edge["dependency"]):
            if key not in nodes:
                if len(nodes) >= MAX_NODES:
                    raise ValueError("topology_bounds_exceeded")
                nodes[key] = {"id": key, "kind": "missing_dependency", "configured": None,
                              "health": "unknown", "reachability": "unknown"}
                forward[key] = set()
                reverse[key] = set()
        a, b = edge["dependent"], edge["dependency"]
        forward[a].add(b)
        reverse[b].add(a)

    def traverse(start, adjacency):
        visited = set()
        queue = deque([start])
        while queue:
            current = queue.popleft()
            for neighbor in sorted(adjacency[current]):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)
        return visited

    cycle_nodes = sorted(key for key in nodes if key in traverse(key, forward))
    concerns = []
    for key, node in sorted(nodes.items()):
        reason = None
        if node["kind"] == "missing_dependency":
            reason = "missing_dependency"
        elif node.get("storage") in {"missing", "invalid_or_unavailable"}:
            reason = node["storage"]
        elif node.get("reachability") in {"disabled", "unreachable", "invalid_configuration"}:
            reason = node["reachability"]
        elif node.get("health") == "unhealthy":
            reason = "unhealthy"
        elif node.get("configured") and node.get("health") == "unknown":
            reason = "health_unverified"
        if reason is not None:
            concerns.append({"node": key, "reason": reason,
                             "potential_dependents": sorted(traverse(key, reverse) - {key})})
    return {"nodes": list(nodes.values()), "edges": edges, "cycle_nodes": cycle_nodes,
            "concerns": concerns, "impact_is_potential_not_observed": True}


def topology_report(entrypoint, root, *, environ=None, cache=None):
    inventory = component_inventory(entrypoint, root, environ=environ, cache=cache)
    rows = [{"id": "master-system", "kind": "native_service", "implemented": True,
             "configured": True, "reachability": "not_applicable", "health": "unknown"},
            *inventory["components"]]
    edges = []
    def edge(dependent, dependency, kind, source):
        edges.append({"dependent": dependent, "dependency": dependency,
                      "kind": kind, "source": source})
    for row in inventory["components"]:
        if row["kind"] == "native_store" and row["configured"]:
            edge("master-system", row["id"], "native_storage", "runtime_owner_inventory")
    layer = ENTRYPOINTS.index(entrypoint)
    if layer >= 1:
        for service in ("msc-ingest-node", "msc-receipt-sandbox"):
            edge("master-system", service, "proxy_dependency", "integrated_runtime_profile")
        # The other containers' effective environment is not visible here.
        # These edges describe checked-in default compose wiring only.
        edge("msc-ingest-node", "master-system", "callback_default", "repository_compose")
        edge("msc-ingest-node", "msc-receipt-sandbox", "delivery_default", "repository_compose")
    if layer >= 3 and any(row["id"] == "msc-secure-connector" and row["configured"] for row in rows):
        edge("master-system", "msc-secure-connector", "optional_admin_dependency", "runtime_configuration")
        edge("msc-secure-connector", "master-system", "proxy_default", "repository_unraid_compose")
    graph = dependency_graph(rows, edges)
    return {"schema": SCHEMA, "entrypoint": entrypoint, **graph,
            "complete_project_topology": False, "live_network_discovery": False,
            "grants_authority": False, "host_acceptance_verified": False}
