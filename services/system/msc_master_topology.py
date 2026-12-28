"""PR37-006: evidence-aware, bounded dependency and impact graph.

Edges are native runtime or repository deployment declarations, not observed
network flows. Unknown health never establishes readiness or authorizes repair.
"""
from __future__ import annotations

from collections import deque, OrderedDict
from threading import Lock
from datetime import datetime, timezone
import math
import json

from services.system.msc_master_ownership import ENTRYPOINTS
from services.system.msc_master_inventory import component_inventory

SCHEMA = "MSC-MASTER-TOPOLOGY-1.0"
TOPOLOGY_PATH = "/api/master/topology"
MAX_NODES = 128
MAX_EDGES = 256
MAX_DERIVED_CACHE = 8
MAX_DERIVED_CACHE_BYTES = 256 * 1024
_DERIVED_CACHE = OrderedDict()
_DERIVED_LOCK = Lock()
_DERIVED_NODE_FIELDS = ("id","kind","configured","health","reachability","storage","blocked_reason","source_revision","freshness")
_DERIVED_EDGE_FIELDS = ("dependent","dependency","kind","source")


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
            reason = node.get("blocked_reason") or "health_unverified"
        if reason is not None:
            concerns.append({"node": key, "reason": reason,
                             "potential_dependents": sorted(traverse(key, reverse) - {key})})
    return {"nodes": list(nodes.values()), "edges": edges, "cycle_nodes": cycle_nodes,
            "concerns": concerns, "impact_is_potential_not_observed": True}


def _derived_topology(rows, edges):
    """Cache only bounded redacted structural analysis, never probe rows.

    All current source rows/age/health are obtained and classified anew.
    Changes to a relevant status, source revision or declared edge invalidate
    analysis. No auth, grant, raw data or stale response is cached.
    """
    node_values = tuple(tuple(row.get(field) for field in _DERIVED_NODE_FIELDS) for row in rows)
    edge_values = tuple(tuple(edge.get(field) for field in _DERIVED_EDGE_FIELDS) for edge in edges)
    def bounded(value):
        return value is None or type(value) is bool or (type(value) is str and len(value)<=128)
    # A claimed current observation without a revision cannot establish
    # reuse. Static/unverified nodes may still contribute topology shape,
    # but current observations must carry a bounded, explicit revision.
    unrevisioned_current=any(
        row.get("freshness")=="current" and (
            type(row.get("source_revision")) is not str
            or not row["source_revision"].strip()
            or row["source_revision"]!=row["source_revision"].strip()
            or len(row["source_revision"])>128)
        for row in rows)
    if (len(rows)>MAX_NODES or len(edges)>MAX_EDGES or unrevisioned_current or
            any(not bounded(value) for row in (*node_values,*edge_values) for value in row)):
        return dependency_graph(rows,edges),False
    key = (node_values,edge_values)
    with _DERIVED_LOCK:
        cached=_DERIVED_CACHE.get(key)
        reused=cached is not None
        if cached is None:
            projected=[dict(zip(_DERIVED_NODE_FIELDS,row)) for row in node_values]
            declared=[dict(zip(_DERIVED_EDGE_FIELDS,row)) for row in edge_values]
            derived=dependency_graph(projected,declared)
            known={row["id"] for row in rows}
            hit=(tuple(derived["cycle_nodes"]),
                 tuple((r["node"],r["reason"],tuple(r["potential_dependents"])) for r in derived["concerns"]),
                 tuple(r["id"] for r in derived["nodes"] if r["id"] not in known))
            # Deterministic encoded key+value bytes, not a claim about exact
            # Python allocator overhead. An oversized computed projection is
            # returned intact, not retained or truncated to fit.
            cost=len(json.dumps((key,hit),ensure_ascii=True,separators=(",",":")).encode("ascii"))
            if cost<=MAX_DERIVED_CACHE_BYTES:
                while _DERIVED_CACHE and (len(_DERIVED_CACHE)>=MAX_DERIVED_CACHE or
                     sum(entry[1] for entry in _DERIVED_CACHE.values())+cost>MAX_DERIVED_CACHE_BYTES):
                    _DERIVED_CACHE.popitem(last=False)
                _DERIVED_CACHE[key]=(hit,cost)
        else:
            hit,cost=cached
            _DERIVED_CACHE.move_to_end(key)
    cycles,concerns,missing=hit
    graph={"nodes":[*(dict(row) for row in rows),*({"id":key,"kind":"missing_dependency","configured":None,
                            "health":"unknown","reachability":"unknown"} for key in missing)],
           "edges":edges,"cycle_nodes":list(cycles),
           "concerns":[{"node":node,"reason":reason,"potential_dependents":list(dependents)}
                       for node,reason,dependents in concerns],
           "impact_is_potential_not_observed":True}
    return graph,reused


def _observation_metadata_valid(row):
    age, ttl = row.get("evidence_age_seconds"), row.get("freshness_ttl_seconds")
    revision, observed = row.get("source_revision"), row.get("last_observation_at")
    if (type(age) not in (int, float) or type(ttl) not in (int, float)
            or not 0 <= age < ttl
            or not isinstance(revision, str) or not revision.strip() or len(revision) > 128
            or not isinstance(observed, str) or len(observed) > 128):
        return False
    try:
        if not math.isfinite(age) or not math.isfinite(ttl):
            return False
        stamp = datetime.fromisoformat(observed)
        return stamp.tzinfo is not None and stamp.utcoffset() is not None
    except (ValueError, OverflowError):
        return False


def topology_report(entrypoint, root, *, environ=None, cache=None):
    inventory = component_inventory(entrypoint, root, environ=environ, cache=cache)
    rows = [{"id": "master-system", "kind": "native_service", "implemented": True,
             "configured": True, "reachability": "not_applicable", "health": "unknown"},
            *(dict(row) for row in inventory["components"])]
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
    # A responding endpoint is not proof of health; a fixture is not native
    # evidence. Path inspection establishes presence only.
    observed_at = datetime.now(timezone.utc).isoformat()
    for row in rows:
        source = row.get("evidence")
        native = source == "native_health_http" and row.get("freshness") == "current"
        current = native and _observation_metadata_valid(row)
        invalid_metadata = native and not current
        if invalid_metadata:
            row["freshness"] = "unverified"
            row["reachability"] = "unknown"
            # A malformed supposed current observation cannot be emitted as
            # authoritative metadata (including non-finite JSON numerics).
            for field in ("evidence_age_seconds", "freshness_ttl_seconds",
                          "source_revision", "last_observation_at"):
                row[field] = None
        row["health_current"] = bool(current and row.get("health") in {"healthy","unhealthy"})
        if not current:
            row["health"] = "unknown"
            if row.get("freshness") in {"stale","pending"}:
                row["reachability"] = "unknown"
            if row.get("kind") == "native_service" and row.get("configured") and source in {"injected_probe","synthetic_fixture"}:
                row["reachability"] = "unknown"
        if row.get("kind") == "native_store" and row.get("configured"):
            row["last_observation_at"] = observed_at
            row["freshness"] = "presence_only"
        row.setdefault("last_observation_at",None)
        row.setdefault("source_revision",None)
        row.setdefault("freshness","unverified")
        row.setdefault("evidence_age_seconds",None)
        if invalid_metadata:
            row["blocked_reason"] = "invalid_observation_metadata"
        elif row.get("freshness") == "stale":
            row["blocked_reason"] = "stale_observation"
        elif row.get("freshness") == "pending":
            row["blocked_reason"] = "probe_pending"
        elif row.get("storage") in {"missing","invalid_or_unavailable"}:
            row["blocked_reason"] = row["storage"]
        elif row.get("reachability") in {"disabled","unreachable","invalid_configuration"}:
            row["blocked_reason"] = row["reachability"]
        elif row.get("health") == "unhealthy":
            row["blocked_reason"] = "unhealthy"
        elif not row["health_current"]:
            row["blocked_reason"] = "health_unverified" if row.get("configured") else "not_configured"
        else:
            row["blocked_reason"] = None
    graph, reused = _derived_topology(rows, edges)
    graph["derived_projection_cache_reused"] = reused
    graph["cache_scope"] = "redacted_structural_analysis_only"
    graph["derived_cache_limits"] = {"entries":MAX_DERIVED_CACHE,"encoded_payload_bytes":MAX_DERIVED_CACHE_BYTES,
                                      "allocator_heap_bytes_verified":False}
    graph["observation_generated_at"] = observed_at
    graph["source_revision_scope"] = "process_local_probe_completion"
    graph["all_required_healthy"] = False
    graph["global_health_verified"] = False
    return {"schema": SCHEMA, "entrypoint": entrypoint, **graph,
            "complete_project_topology": False, "live_network_discovery": False,
            "grants_authority": False, "host_acceptance_verified": False}
