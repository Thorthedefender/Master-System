"""PR37-004: read-only evidence inventory, never an authority grant.

Only fixed native health endpoints are queried. A bounded, single-flight cache
isolates DNS/socket stalls from request threads; no request-supplied targets,
redirects, proxy credentials, response bodies or URLs enter the inventory.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from services.system.msc_clock_integrity import peer_clock_report
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from services.system.msc_master_ownership import ENTRYPOINTS, STORES, owned_path, OwnershipError
from services.system.msc_master_config import startup_value
from services.system.msc_master_lab_registry import registry_report

SCHEMA = "MSC-MASTER-COMPONENT-INVENTORY-1.0"
INVENTORY_PATH = "/api/master/component-inventory"
TTL_SECONDS = 30
MAX_RESPONSE = 16384
_EXTERNAL = {
    "msc-ingest-node": ("MASTER_INGEST_URL", "http://msc-ingest-node:8085", 1),
    "msc-receipt-sandbox": ("MASTER_SANDBOX_URL", "http://msc-receipt-sandbox:8090", 1),
    "msc-secure-connector": ("MSC_CONNECTOR_INTERNAL_URL", "", 3),
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _probe(base):
    try:
        parsed = urlsplit(base)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or
                parsed.username is not None or parsed.password is not None or
                parsed.query or parsed.fragment or parsed.path not in {"", "/"}):
            return "invalid_configuration", "unknown"
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        req = urllib.request.Request(base.rstrip("/") + "/health",
                                     headers={"Accept": "application/json"})
        start_wall, start_mono = datetime.now(timezone.utc), time.monotonic()
        with opener.open(req, timeout=2) as response:
            clock = peer_clock_report(response.headers.get("Date"), start_wall,
                                      datetime.now(timezone.utc), time.monotonic() - start_mono)
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                return "reachable", "unknown", clock
            try:
                body = json.loads(raw)
            except (ValueError, UnicodeError):
                return "reachable", "unknown", clock
            health = body.get("ok") if isinstance(body, dict) else None
            return "reachable", "healthy" if health is True else "unhealthy" if health is False else "unknown", clock
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        return "reachable", "unhealthy" if code >= 500 else "unknown"
    except (OSError, ValueError):
        return "unreachable", "unknown"


class ProbeCache:
    """At most one in-flight daemon per fixed component, even if DNS stalls."""
    def __init__(self, probe=_probe, clock=time.monotonic, *, evidence_source=None):
        self.evidence_source = evidence_source or ('native_health_http' if probe is _probe else 'injected_probe')
        if self.evidence_source not in {'native_health_http', 'injected_probe', 'synthetic_fixture'} or (probe is not _probe and self.evidence_source == 'native_health_http') or (probe is _probe and self.evidence_source != 'native_health_http'):
            raise ValueError('invalid_probe_evidence_source')
        self.probe = probe
        self.clock = clock
        self.lock = threading.Lock()
        self.pending = set()
        self.results = {}
        self.epoch = uuid.uuid4().hex
        self.revision = 0

    def _run(self, name, base):
        try:
            observed = self.probe(base)
            reachability, health = observed[:2]
            clock = observed[2] if len(observed) == 3 else {"status": "unknown"}
        except Exception:
            reachability, health = "unknown", "unknown"
            clock = {"status": "unknown"}
        with self.lock:
            self.revision += 1
            self.results[name] = (base, self.clock(), reachability, health, clock,
                                  datetime.now(timezone.utc).isoformat(),
                                  self.epoch + ':' + str(self.revision))
            self.pending.discard(name)

    def observe(self, name, base):
        if name not in _EXTERNAL:
            raise ValueError("unknown_probe_component")
        with self.lock:
            record = self.results.get(name)
            if record is not None and record[0] == base:
                age = self.clock() - record[1]
                if 0 <= age < TTL_SECONDS:
                    return {"reachability": record[2], "health": record[3],
                            "evidence_age_seconds": round(age, 3), "evidence": self.evidence_source,
                            "clock_integrity": dict(record[4]), "freshness": "current",
                            "last_observation_at": record[5], "source_revision": record[6],
                            "last_observed_health": record[3], "freshness_ttl_seconds": TTL_SECONDS}
            if name not in self.pending:
                self.pending.add(name)
                try:
                    threading.Thread(target=self._run, args=(name, base), daemon=True,
                                     name="msc-inventory-" + name).start()
                except Exception:
                    self.pending.discard(name)
            same = record is not None and record[0] == base
            age = self.clock() - record[1] if same else None
            return {"reachability": "unknown", "health": "unknown",
                    "evidence_age_seconds": round(age,3) if age is not None and age >= 0 else None,
                    "evidence": "stale_or_pending",
                    "freshness": "stale" if same else "pending",
                    "last_observation_at": record[5] if same else None,
                    "source_revision": record[6] if same else None,
                    "last_observed_health": record[3] if same else None,
                    "last_observation_source": self.evidence_source if same else None,
                    "freshness_ttl_seconds": TTL_SECONDS}


_CACHE = ProbeCache()


def component_inventory(entrypoint, root, *, environ=None, cache=None):
    if entrypoint not in ENTRYPOINTS:
        raise ValueError("unknown_master_entrypoint")
    use_startup = environ is None
    environ = os.environ if environ is None else environ
    cache = _CACHE if cache is None else cache
    layer = ENTRYPOINTS.index(entrypoint)
    rows = []
    for index, owner in enumerate(ENTRYPOINTS):
        for filename in STORES[owner]:
            active = index <= layer
            storage = "not_configured"
            if active:
                try:
                    path = owned_path(Path(root), owner, filename)
                    storage = "present" if path.is_file() else "missing"
                except (OSError, OwnershipError, RuntimeError):
                    storage = "invalid_or_unavailable"
            rows.append({"id": filename, "kind": "native_store", "owner": owner,
                         "implemented": True, "configured": active, "storage": storage,
                         "reachability": "not_applicable", "health": "unknown",
                         "evidence": "local_path_inspection", "evidence_age_seconds": 0})
    for name, (key, default, minimum) in _EXTERNAL.items():
        base = (startup_value(key, lambda: environ.get(key, default)) if use_startup else environ.get(key, default)).strip() if layer >= minimum else ""
        status = cache.observe(name, base) if base else {
            "reachability": "disabled", "health": "unknown", "evidence": "configuration",
            "evidence_age_seconds": None}
        rows.append({"id": name, "kind": "native_service", "implemented": True,
                     "configured": bool(base), **status})
    for name in ("ai-master-future", "ai-lab-future"):
        rows.append({"id": name, "kind": "placeholder", "implemented": False,
                     "configured": False, "reachability": "not_applicable", "health": "unknown",
                     "evidence": "repository_placeholder", "evidence_age_seconds": None})
    lab = registry_report(environ=environ)
    rows[-1].update(availability="unavailable", availability_reason="lab_runtime_not_implemented",
                    planning_registry_status=lab["status"], approved_planning_count=len(lab["items"]),
                    dispatch_allowed=False)
    return {"schema": SCHEMA, "entrypoint": entrypoint, "components": rows,
            "complete_project_inventory": False, "grants_authority": False,
            "host_acceptance_verified": False}
