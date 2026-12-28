#!/usr/bin/env python3
"""Master System runtime with cross-system Control Center wiring.

The existing Master runtime remains authoritative for its own state. This layer
adds dedicated UI surfaces and explicit HTTP service boundaries, including a
Master-owned persistent cognitive-fabric graph, differentiated Memory Fabric,
World Model + Prediction Fabric, a safe data-only Logic Fabric rule engine, and
a bounded cognitive-cycle coordinator.

Cross-service proxies never open service databases or downstream volumes.
Runtime deployment remains host-side; client binaries exposed here are
read-only files pre-staged and hash-verified by the Windows update staging
script. Cognitive cycles produce candidate state only and never execute an
external action.
"""
from __future__ import annotations

import http.client
import json
import sqlite3
import os
import re
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from services.system.msc_master_ownership import claim_entrypoint, owned_path
from services.system.msc_master_config import startup_value
from services.system.msc_master_write_arbitration import WriteConflict
from services.system.msc_master_compatibility import CompatibilityError, ROUTES, negotiate
from services.fabric.msc_reasoning_request import preflight_http, read_cycle_body
from services.fabric.msc_context_manifest import bind_preflight, ContextHold
from services.fabric.msc_reasoning_outcome import failure as reasoning_failure, success as reasoning_success
from services.fabric.msc_temporal_context import TemporalHold
from services.system.msc_master_entrypoint import CONTRACT_PATH, runtime_contract, serve_master
from services.system.msc_cross_store_snapshot import capture
from services.system.msc_master_runtime_context import reject_body_context

if __name__ == "__main__":
    claim_entrypoint("server_integrated", Path(__file__).resolve().parent)

import server as master
from services.fabric.msc_cognitive_cycle import CognitiveCycleEngine
from services.fabric.msc_extended_fabrics import ExpandedCognitiveFabricStore
from services.fabric.msc_logic_rules import LogicRuleStore
from services.fabric.msc_memory_fabric import MemoryFabricStore
from services.fabric.msc_world_model import WorldModelStore, StateRevisionConflict
from services.fabric.msc_world_subscription import SubscriptionIntegrityError
from services.system.msc_master_inventory import component_inventory
from services.system.msc_deployment_observation import deployment_observation
from services.system.msc_master_degraded_policy import proxy_write_held


ROOT = Path(__file__).resolve().parent
INGEST_UPSTREAM = startup_value("MASTER_INGEST_URL", lambda: os.environ.get("MASTER_INGEST_URL", "http://msc-ingest-node:8085").rstrip("/"))
SANDBOX_UPSTREAM = startup_value("MASTER_SANDBOX_URL", lambda: os.environ.get("MASTER_SANDBOX_URL", "http://msc-receipt-sandbox:8090").rstrip("/"))
DASHBOARD_PAGE = master.WEB / "routes" / "master" / "dashboard" / "index.html"
NODE_PAGE = master.WEB / "routes" / "master" / "node" / "index.html"
CONTROL_PAGE = master.WEB / "routes" / "master" / "control" / "index.html"
INGEST_PAGE = master.WEB / "routes" / "master" / "ingest" / "index.html"
PEOPLE_PAGE = master.WEB / "routes" / "master" / "people" / "index.html"
HANDOFF_LAB_PAGE = master.WEB / "routes" / "master" / "handoff-lab" / "index.html"
UPDATES_PAGE = master.WEB / "routes" / "master" / "updates" / "index.html"
FABRICS_PAGE = master.WEB / "routes" / "master" / "fabrics" / "index.html"
BRAIN_PAGE = master.WEB / "routes" / "master" / "brain" / "index.html"
MEMORY_PAGE = master.WEB / "routes" / "master" / "memory" / "index.html"
WORLD_PAGE = master.WEB / "routes" / "master" / "world" / "index.html"
INGEST_FIXTURE = master.WEB / "fixtures" / "msc-ingest-control-center-v1.json"
UPDATE_MANIFEST = Path(startup_value("MASTER_UPDATE_MANIFEST", lambda: os.environ.get("MASTER_UPDATE_MANIFEST", str(ROOT / "config" / "msc-update-manifest.json"))))
UPDATE_STATE_DIR = Path(startup_value("MASTER_UPDATE_STATE_DIR", lambda: os.environ.get("MASTER_UPDATE_STATE_DIR", "/update-state")))
UPDATE_CACHE_DIR = Path(startup_value("MASTER_UPDATE_CACHE_DIR", lambda: os.environ.get("MASTER_UPDATE_CACHE_DIR", "/update-cache")))
PROXY_MAX_BODY = startup_value("MASTER_INGEST_PROXY_MAX_BODY", lambda: int(os.environ.get("MASTER_INGEST_PROXY_MAX_BODY", str(64 * 1024 * 1024))))
INGEST_UPLOAD_MAX_BODY = startup_value("MASTER_INGEST_UPLOAD_MAX_BODY", lambda: int(os.environ.get("MASTER_INGEST_UPLOAD_MAX_BODY", str(8 * 1024 * 1024 * 1024))))
PROXY_TIMEOUT = startup_value("MASTER_INGEST_PROXY_TIMEOUT_SECONDS", lambda: float(os.environ.get("MASTER_INGEST_PROXY_TIMEOUT_SECONDS", "900")))
CLIENT_TYPES = {
    "desktop": ("application/vnd.microsoft.portable-executable", ".exe"),
    "android": ("application/vnd.android.package-archive", ".apk"),
}
FABRIC_STORE = ExpandedCognitiveFabricStore(owned_path(master.STATE_DIR, "server_integrated", "cognitive-fabric.sqlite3"))
LOGIC_STORE = LogicRuleStore(owned_path(master.STATE_DIR, "server_integrated", "logic-fabric.sqlite3"))
MEMORY_STORE = MemoryFabricStore(owned_path(master.STATE_DIR, "server_integrated", "memory-fabric.sqlite3"), FABRIC_STORE)
WORLD_STORE = WorldModelStore(owned_path(master.STATE_DIR, "server_integrated", "world-model.sqlite3"), FABRIC_STORE, MEMORY_STORE)
CYCLE_ENGINE = CognitiveCycleEngine(owned_path(master.STATE_DIR, "server_integrated", "cognitive-cycles.sqlite3"), FABRIC_STORE, LOGIC_STORE, MEMORY_STORE, world=WORLD_STORE)


def _read_json(path: Path) -> dict | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return None
    return raw if isinstance(raw, dict) else None


def _client_artifact(platform: str) -> dict:
    if platform not in CLIENT_TYPES:
        return {"platform": platform, "available": False, "error": "unsupported_platform"}
    meta_path = UPDATE_CACHE_DIR / platform / "latest.json"
    meta = _read_json(meta_path)
    if not meta:
        return {"platform": platform, "available": False, "error": "not_staged"}
    filename = str(meta.get("filename") or "")
    if not filename or Path(filename).name != filename:
        return {"platform": platform, "available": False, "error": "invalid_metadata"}
    expected_ext = CLIENT_TYPES[platform][1]
    if Path(filename).suffix.lower() != expected_ext:
        return {"platform": platform, "available": False, "error": "invalid_artifact_type"}
    artifact = UPDATE_CACHE_DIR / platform / filename
    if not artifact.is_file():
        return {"platform": platform, "available": False, "error": "artifact_missing"}
    sha256 = str(meta.get("sha256") or "").lower()
    if len(sha256) != 64 or any(ch not in "0123456789abcdef" for ch in sha256):
        return {"platform": platform, "available": False, "error": "invalid_checksum_metadata"}
    return {
        **meta,
        "platform": platform,
        "available": True,
        "download_url": f"/api/update/download/{platform}",
        "size_bytes": artifact.stat().st_size,
    }


def _read_text_tail(path: Path, *, max_chars: int = 12000) -> str | None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    text = text[-max(1, int(max_chars)):]
    sensitive = re.compile(
        r"(?i)(token|password|passphrase|secret|private[_ -]?key|api[_ -]?key|authorization|cookie)"
    )
    scrubbed = []
    for line in text.splitlines():
        if sensitive.search(line) and (":" in line or "=" in line):
            head = re.split(r"[:=]", line, maxsplit=1)[0]
            scrubbed.append(head[:160] + ": [REDACTED]")
        else:
            scrubbed.append(line)
    value = "\n".join(scrubbed).strip()
    return value or None


def _update_status_payload() -> dict:
    manifest = _read_json(UPDATE_MANIFEST) or {
        "schema": "MSC-UPDATE-MANIFEST-1.0",
        "channel": "deploy-approved",
        "runtime": {"delivery": "push-plus-pull-safety-net"},
        "desktop": {"version": "unknown", "status": "manifest-unavailable"},
        "android": {"version": "unknown", "status": "manifest-unavailable"},
    }
    checker = _read_json(UPDATE_STATE_DIR / "update-status.json")
    deployment = _read_json(UPDATE_STATE_DIR / "deploy-state.json")
    continuity = _read_json(UPDATE_STATE_DIR / "connector-continuity.json")
    pre_connector = _read_json(UPDATE_STATE_DIR / "pre-update-connector.json")
    post_connector = _read_json(UPDATE_STATE_DIR / "post-update-connector.json")
    prebuild_log_tail = _read_text_tail(UPDATE_STATE_DIR / "prebuild.log")
    deploy_failure_log_tail = _read_text_tail(
        UPDATE_STATE_DIR / "deploy-failure-diagnostics.log"
    )
    status = (checker or {}).get("status") or ("CURRENT" if deployment else "NOT_CONNECTED")
    clients = {platform: _client_artifact(platform) for platform in CLIENT_TYPES}
    return {
        "ok": True,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "channel": manifest.get("channel", "deploy-approved"),
        "status": status,
        "state_connected": checker is not None or deployment is not None,
        "checker": checker,
        "deployment": deployment,
        "deployment_observation": deployment_observation(checker, deployment),
        "connector_continuity": continuity,
        "pre_update_connector": pre_connector,
        "post_update_connector": post_connector,
        "manifest": manifest,
        "clients": clients,
        "runtime": {
            "deployed_sha": (deployment or {}).get("deployed_sha"),
            "approved_sha": (checker or {}).get("approved_sha"),
            "local_sha": (checker or {}).get("local_sha") or (deployment or {}).get("deployed_sha"),
            "last_check": (checker or {}).get("checked_at_utc"),
            "last_deploy": (deployment or {}).get("deployed_at_utc"),
            "health_url": (deployment or {}).get("health_url"),
            "connector_continuity_verified": bool((continuity or {}).get("ok")),
            "active_devices_before": (continuity or {}).get("before_active"),
            "active_devices_after": (continuity or {}).get("after_active"),
            "deployment_status": (deployment or {}).get("status"),
            "deployment_failure_phase": (deployment or {}).get("failure_phase"),
            "deployment_detail": (deployment or {}).get("detail"),
            "deployment_attempted_sha": (deployment or {}).get("attempted_sha"),
            "deployment_rollback_sha": (deployment or {}).get("rollback_sha"),
            "prebuild_log_tail": prebuild_log_tail,
            "deploy_failure_log_tail": deploy_failure_log_tail,
        },
        "safety": {
            "approval_ref": "deploy-approved",
            "health_gated": True,
            "rollback": True,
            "pre_update_backup": True,
            "connector_continuity_gate": True,
            "post_deploy_readiness_gate": True,
            "host_exec_exposed": False,
            "client_cache_read_only": True,
            "client_hash_required": True,
            "connector_mutation": False,
        },
    }


class H(master.H):
    runtime_entrypoint = "server_integrated"
    server_version = "MasterSystem/integrated-control"

    def _send_file(self, path: Path, content_type: str) -> None:
        try:
            raw = path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body_json(self, max_bytes: int = master.MAX_BODY) -> dict:
        if urlparse(getattr(self,'path','')).path.rstrip('/') == '/api/brain/cycle':
            try:
                return read_cycle_body(self.headers,self.rfile)
            except (ValueError,OSError):
                self.close_connection=True
                raise ValueError('invalid_reasoning_wire_body') from None
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if length < 0 or length > max_bytes:
            raise ValueError("request body too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("invalid JSON body") from exc
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def _fabric_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/fabric/pulse":
                result = FABRIC_STORE.pulse(
                    body.get("source"), body.get("target"),
                    strength=float(body.get("strength", 0.65)),
                    kind=str(body.get("kind") or "signal"),
                    payload=body.get("payload") if isinstance(body.get("payload"), dict) else {},
                )
            elif route == "/api/fabric/learn":
                tags = body.get("tags") or []
                if isinstance(tags, str):
                    tags = [x.strip() for x in tags.split(",") if x.strip()]
                if not isinstance(tags, list):
                    raise ValueError("tags must be a list or comma-separated string")
                result = FABRIC_STORE.learn(
                    subject=body.get("subject"), content=body.get("content"), tags=tags,
                    importance=float(body.get("importance", 0.5)),
                )
            elif route == "/api/fabric/reason":
                premises = body.get("premises") or []
                if isinstance(premises, str):
                    premises = [x.strip() for x in premises.splitlines() if x.strip()]
                if not isinstance(premises, list):
                    raise ValueError("premises must be a list or newline-separated string")
                result = FABRIC_STORE.reason(
                    goal=body.get("goal"), premises=premises, limit=int(body.get("limit", 8)),
                )
            elif route == "/api/fabric/reset-activation":
                result = FABRIC_STORE.reset_activation()
            else:
                return self.json(404, {"ok": False, "error": "fabric_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_fabric_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "fabric_runtime_error", "detail": str(exc)})

    def _brain_post(self, route: str) -> None:
        phase="request"
        try:
            body = self._body_json()
            reject_body_context(body)
            negotiation = negotiate(route, self.runtime_entrypoint, body) if route in ROUTES else None
            if route == "/api/brain/cycle":
                inputs,preflight = preflight_http(body,self.headers)
                phase="runtime"
                with bind_preflight(preflight,entrypoint=self.runtime_entrypoint):
                    result = CYCLE_ENGINE.run(**inputs)
                result = {**result,"reasoning_preflight":preflight,"reasoning_outcome":reasoning_success(result)}
            elif route == "/api/brain/feedback":
                result = CYCLE_ENGINE.feedback(
                    cycle_id=body.get("cycle_id"), outcome=body.get("outcome"),
                    score=float(body.get("score", 0)), notes=body.get("notes") or "",
                )
            elif route == "/api/logic/rules":
                result = LOGIC_STORE.create_rule(
                    name=body.get("name"), when=body.get("when"), then=body.get("then"),
                    priority=int(body.get("priority", 50)), notes=body.get("notes") or "",
                )
            elif route == "/api/logic/rules/toggle":
                result = LOGIC_STORE.set_enabled(body.get("rule_id"), bool(body.get("enabled")))
            else:
                return self.json(404, {"ok": False, "error": "brain_route_not_found"})
            if negotiation is not None:
                result = {**result, "compatibility": negotiation}
            return self.json(200, result)
        except ContextHold as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except PermissionError as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(403, {"ok":False,"error":"reasoning_scope_denied","dispatch_performed":False})
        except CompatibilityError as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except WriteConflict as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(409, exc.receipt())
        except (TypeError, ValueError) as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(400, {"ok": False, "error": "invalid_brain_request", "detail": str(exc)})
        except Exception as exc:
            if route == "/api/brain/cycle":
                status,payload=reasoning_failure(exc,phase)
                return self.json(status,payload)
            return self.json(500, {"ok": False, "error": "brain_runtime_error", "detail": str(exc)})

    def _memory_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/memory/encode":
                tags = body.get("tags") or []
                if isinstance(tags, str):
                    tags = [x.strip() for x in tags.split(",") if x.strip()]
                result = MEMORY_STORE.encode(
                    kind=body.get("kind"),
                    subject=body.get("subject"),
                    content=body.get("content"),
                    tags=tags,
                    importance=float(body.get("importance", 0.5)),
                    confidence=float(body.get("confidence", 0.7)),
                    salience=float(body["salience"]) if body.get("salience") is not None else None,
                    source_kind=body.get("source_kind"),
                    source_ref=body.get("source_ref"),
                    person_ref=body.get("person_ref"),
                    session_ref=body.get("session_ref"),
                )
            elif route == "/api/memory/recall":
                kinds = body.get("kinds")
                if isinstance(kinds, str):
                    kinds = [x.strip() for x in kinds.split(",") if x.strip()]
                result = MEMORY_STORE.recall(
                    query=body.get("query") or "",
                    kinds=kinds,
                    limit=int(body.get("limit", 12)),
                    person_ref=body.get("person_ref"),
                    session_ref=body.get("session_ref"),
                    min_confidence=float(body.get("min_confidence", 0.0)),
                    touch=bool(body.get("touch", True)),
                )
            elif route == "/api/memory/relate":
                result = MEMORY_STORE.relate(
                    source_id=body.get("source_id"), target_id=body.get("target_id"),
                    relation=body.get("relation") or "related_to", weight=float(body.get("weight", 0.7)),
                    evidence=body.get("evidence") or "",
                )
            elif route == "/api/memory/consolidate":
                ids = body.get("memory_ids") or []
                if isinstance(ids, str):
                    ids = [x.strip() for x in ids.split(",") if x.strip()]
                result = MEMORY_STORE.consolidate(ids, mode=body.get("mode") or "deterministic")
            elif route == "/api/memory/decay":
                result = MEMORY_STORE.decay(factor=float(body.get("factor", 0.92)))
            elif route == "/api/memory/archive":
                result = MEMORY_STORE.archive(body.get("memory_id"))
            elif route == "/api/memory/backup":
                result = MEMORY_STORE.backup(label=body.get("label") or "")
            else:
                return self.json(404, {"ok": False, "error": "memory_route_not_found"})
            return self.json(200, result)
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_memory_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "memory_runtime_error", "detail": str(exc)})

    def _world_post(self, route: str) -> None:
        try:
            body = self._body_json()
            if route == "/api/world/subscription/advance":
                if set(body) - {"expected_cursor", "limit"} or "expected_cursor" not in body:
                    raise ValueError("invalid_subscription_request")
                result = WORLD_STORE.advance_subscription(expected_cursor=body["expected_cursor"], limit=body.get("limit", 50))
                return self.json(200 if result["ok"] else 409, result)
            expected = body.get("expected_revision")
            if "expected_revision" in body and (type(expected) is not int or expected < 0):
                raise ValueError("invalid_expected_revision")
            if route == "/api/world/simulate" and "expected_revision" in body:
                raise ValueError("simulation_revision_fence_not_supported")
            if route == "/api/world/observe":
                result = WORLD_STORE.observe(
                    kind=body.get("kind") or "entity",
                    name=body.get("name"),
                    state=body.get("state") or {},
                    confidence=float(body.get("confidence", 0.8)),
                    salience=float(body.get("salience", 0.5)),
                    source_kind=body.get("source_kind"),
                    source_ref=body.get("source_ref"),
                    entity_id=body.get("entity_id"), expected_revision=expected, temporal=body.get("temporal"),
                )
            elif route == "/api/world/relate":
                result = WORLD_STORE.relate(
                    source_id=body.get("source_id"), predicate=body.get("predicate") or "related_to",
                    target_id=body.get("target_id"), confidence=float(body.get("confidence", 0.8)),
                    evidence=body.get("evidence") or "", expected_revision=expected,
                )
            elif route == "/api/world/simulate":
                changes = body.get("changes") or []
                assumptions = body.get("assumptions") or []
                if not isinstance(changes, list) or not isinstance(assumptions, list):
                    raise ValueError("changes and assumptions must be lists")
                result = WORLD_STORE.simulate(changes=changes, assumptions=assumptions)
            elif route == "/api/world/predict":
                basis = body.get("basis") or []
                if isinstance(basis, str):
                    basis = [x.strip() for x in basis.split(",") if x.strip()]
                result = WORLD_STORE.predict(
                    subject=body.get("subject"), expected=body.get("expected") or {},
                    basis=basis, confidence=float(body.get("confidence", 0.6)), expected_revision=expected,
                )
            elif route == "/api/world/resolve":
                result = WORLD_STORE.resolve_prediction(
                    prediction_id=body.get("prediction_id"), observed=body.get("observed") or {},
                    notes=body.get("notes") or "", expected_revision=expected,
                )
            else:
                return self.json(404, {"ok": False, "error": "world_route_not_found"})
            return self.json(200, result)
        except SubscriptionIntegrityError:
            return self.json(409, {"ok": False, "error": "subscription_integrity_hold", "mutation_held": True})
        except TemporalHold as exc:
            return self.json(409, exc.receipt())
        except StateRevisionConflict as exc:
            return self.json(409, exc.receipt())
        except (TypeError, ValueError) as exc:
            return self.json(400, {"ok": False, "error": "invalid_world_request", "detail": str(exc)})
        except Exception as exc:
            return self.json(500, {"ok": False, "error": "world_runtime_error", "detail": str(exc)})

    def _send_client_download(self, platform: str) -> None:
        info = _client_artifact(platform)
        if not info.get("available"):
            return self.json(404, {"ok": False, "error": info.get("error", "client_update_not_available"), "platform": platform})
        filename = str(info["filename"])
        path = UPDATE_CACHE_DIR / platform / filename
        content_type = CLIENT_TYPES[platform][0]
        try:
            size = path.stat().st_size
            handle = path.open("rb")
        except OSError:
            return self.json(404, {"ok": False, "error": "artifact_missing", "platform": platform})
        with handle:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("Content-Length", str(size))
            self.send_header("X-MSC-Version", str(info.get("version") or "unknown"))
            self.send_header("X-Content-SHA256", str(info.get("sha256") or ""))
            self.end_headers()
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _proxy_resource_limits(self):
        rollout = getattr(self.server, 'master_config_rollout', None)
        if rollout is not None:
            try:
                return rollout.snapshot()["limits"]
            except (OSError, ValueError, RuntimeError, sqlite3.Error):
                pass
        elif not getattr(self.server, 'master_config_rollout_required', False):
            return {"MASTER_INGEST_PROXY_MAX_BODY": PROXY_MAX_BODY,
                    "MASTER_INGEST_UPLOAD_MAX_BODY": INGEST_UPLOAD_MAX_BODY,
                    "MASTER_INGEST_PROXY_TIMEOUT_SECONDS": PROXY_TIMEOUT}
        self.close_connection = True
        self.json(503, {"ok": False, "error": "rollout_envelope_unavailable", "mutation_dispatched": False})
        return None

    def _proxy_stream_upload(self, upstream: str, *, label: str, limits=None) -> None:
        """Stream a browser ingest upload to the ingest node without RAM buffering."""
        if limits is None:
            limits = self._proxy_resource_limits()
            if limits is None:
                return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return self.json(400, {"ok": False, "error": "invalid Content-Length"})
        if length <= 0:
            return self.json(400, {"ok": False, "error": "empty upload"})
        if length > limits["MASTER_INGEST_UPLOAD_MAX_BODY"]:
            return self.json(413, {
                "ok": False,
                "error": "payload too large",
                "max_bytes": limits["MASTER_INGEST_UPLOAD_MAX_BODY"],
            })

        target = urlparse(upstream + self.path)
        if target.scheme not in {"http", "https"} or not target.hostname:
            return self.json(502, {"ok": False, "error": f"{label}_upstream_invalid"})
        request_target = target.path or "/"
        if target.query:
            request_target += "?" + target.query

        connection_cls = (
            http.client.HTTPSConnection if target.scheme == "https"
            else http.client.HTTPConnection
        )
        connection = connection_cls(
            target.hostname,
            target.port,
            timeout=limits["MASTER_INGEST_PROXY_TIMEOUT_SECONDS"],
        )
        headers = {
            "Accept": self.headers.get("Accept", "application/json"),
            "Content-Type": self.headers.get("Content-Type", "application/octet-stream"),
            "Content-Length": str(length),
        }

        try:
            connection.putrequest("POST", request_target)
            for key, value in headers.items():
                connection.putheader(key, value)
            connection.endheaders()

            remaining = length
            while remaining:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ConnectionError(
                        f"client upload ended early with {remaining} byte(s) remaining"
                    )
                connection.send(chunk)
                remaining -= len(chunk)

            response = connection.getresponse()
            raw = response.read()
            self._relay(
                int(response.status),
                response.getheader("Content-Type"),
                raw,
            )
        except (OSError, TimeoutError, http.client.HTTPException, ConnectionError) as exc:
            self.json(
                502,
                {
                    "ok": False,
                    "error": f"{label}_upstream_unavailable",
                    "detail": str(exc),
                    "upstream": upstream,
                },
            )
        finally:
            connection.close()

    def _proxy(self, method: str, upstream: str, *, label: str, allow_body: bool) -> None:
        limits = self._proxy_resource_limits()
        if limits is None:
            return
        if method in {"POST", "DELETE"} and label in {"ingest", "sandbox"}:
            evidence = component_inventory(self.runtime_entrypoint, master.STATE_DIR)
            if proxy_write_held(method, label, evidence):
                self.close_connection = True
                return self.json(503, {"ok": False, "error": "proxy_dependency_unavailable",
                                       "dependency": label, "mutation_dispatched": False})
        if (
            method == "POST"
            and upstream == INGEST_UPSTREAM
            and (urlparse(self.path).path.rstrip("/") or "/") == "/api/ingest/upload"
        ):
            return self._proxy_stream_upload(upstream, label=label, limits=limits)

        body = None
        if method == "POST":
            if not allow_body:
                return self.json(405, {"ok": False, "error": "method_not_allowed"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid Content-Length"})
            if length > limits["MASTER_INGEST_PROXY_MAX_BODY"]:
                return self.json(413, {"ok": False, "error": "payload too large"})
            body = self.rfile.read(length) if length else b"{}"

        target = upstream + self.path
        headers = {"Accept": "application/json"}
        if method == "POST":
            headers["Content-Type"] = self.headers.get("Content-Type", "application/json")
        request = Request(target, data=body, method=method, headers=headers)

        try:
            with urlopen(request, timeout=limits["MASTER_INGEST_PROXY_TIMEOUT_SECONDS"]) as response:
                self._relay(response.status, response.headers.get("Content-Type"), response.read())
        except HTTPError as exc:
            self._relay(exc.code, exc.headers.get("Content-Type"), exc.read())
        except (URLError, TimeoutError, OSError) as exc:
            self.json(502, {"ok": False, "error": f"{label}_upstream_unavailable", "detail": str(exc), "upstream": upstream})

    def _relay(self, status: int, content_type: str | None, raw: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type or "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        if self._boot_read_held():
            return
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")
        if route == "/master/dashboard":
            return self._send_file(DASHBOARD_PAGE, "text/html; charset=utf-8")
        if route == "/master/node":
            return self._send_file(NODE_PAGE, "text/html; charset=utf-8")
        if route == "/master/control":
            return self._send_file(CONTROL_PAGE, "text/html; charset=utf-8")
        if route == "/master/ingest":
            return self._send_file(INGEST_PAGE, "text/html; charset=utf-8")
        if route == "/master/people":
            return self._send_file(PEOPLE_PAGE, "text/html; charset=utf-8")
        if route == "/master/handoff-lab":
            return self._send_file(HANDOFF_LAB_PAGE, "text/html; charset=utf-8")
        if route == "/master/updates":
            return self._send_file(UPDATES_PAGE, "text/html; charset=utf-8")
        if route == "/master/fabrics":
            return self._send_file(FABRICS_PAGE, "text/html; charset=utf-8")
        if route == "/master/brain":
            return self._send_file(BRAIN_PAGE, "text/html; charset=utf-8")
        if route == "/master/memory":
            return self._send_file(MEMORY_PAGE, "text/html; charset=utf-8")
        if route == "/master/world":
            return self._send_file(WORLD_PAGE, "text/html; charset=utf-8")
        if parsed.path == "/api/fabric/state":
            query = parse_qs(parsed.query)
            try:
                event_limit = int((query.get("event_limit") or [40])[0])
                memory_limit = int((query.get("memory_limit") or [30])[0])
                return self.json(200, FABRIC_STORE.snapshot(event_limit=event_limit, memory_limit=memory_limit))
            except ValueError as exc:
                return self.json(400, {"ok": False, "error": "invalid_fabric_query", "detail": str(exc)})
        if parsed.path == "/api/logic/state":
            return self.json(200, LOGIC_STORE.state())
        if parsed.path == "/api/brain/state":
            result = capture(master.STATE_DIR, CYCLE_ENGINE.state)
            return self.json(200 if result.get('ok') else 503, result)
        if parsed.path == "/api/memory/state":
            query = parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or [40])[0])
                return self.json(200, MEMORY_STORE.state(limit=limit))
            except ValueError as exc:
                return self.json(400, {"ok": False, "error": "invalid_memory_query", "detail": str(exc)})
        if parsed.path == "/api/memory/health":
            query = parse_qs(parsed.query)
            deep_raw = str((query.get("deep") or ["false"])[0]).strip().lower()
            if deep_raw not in {"1", "true", "yes", "on", "0", "false", "no", "off"}:
                return self.json(400, {"ok": False, "error": "invalid_memory_health_query"})
            deep = deep_raw in {"1", "true", "yes", "on"}
            result = MEMORY_STORE.health(deep=deep)
            return self.json(200 if result.get("ok") else 503, result)
        if route.startswith("/api/memory/item/"):
            memory_id = route.rsplit("/", 1)[-1]
            item = MEMORY_STORE.get(memory_id)
            if not item:
                return self.json(404, {"ok": False, "error": "memory_not_found"})
            return self.json(200, {"ok": True, "memory": item, "links": MEMORY_STORE.links_for(memory_id)})
        if parsed.path == "/api/world/reconciliation":
            query = parse_qs(parsed.query, keep_blank_values=True)
            try:
                if set(query) - {"lane", "after", "upper", "limit"} or any(len(v) != 1 for v in query.values()):
                    raise ValueError("invalid_reconciliation_query")
                args = {"lane": query.get("lane", ["feed"])[0],
                        "after": int(query.get("after", ["0"])[0]),
                        "limit": int(query.get("limit", ["50"])[0])}
                if "upper" in query:
                    args["upper"] = int(query["upper"][0])
                return self.json(200, WORLD_STORE.reconciliation_preview(**args))
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid_reconciliation_query"})
            except (sqlite3.Error, SubscriptionIntegrityError):
                return self.json(503, {"ok": False, "error": "reconciliation_unavailable"})
        if parsed.path == "/api/world/subscription":
            try:
                return self.json(200, WORLD_STORE.subscription_status())
            except (sqlite3.Error, SubscriptionIntegrityError):
                return self.json(503, {"ok": False, "error": "subscription_unavailable"})
        if parsed.path == "/api/world/state":
            query = parse_qs(parsed.query)
            try:
                limit = int((query.get("limit") or [50])[0])
                result = WORLD_STORE.state(limit=limit)
                result["degraded_read_only"] = self._boot_snapshot()["stage"] == "degraded"
                return self.json(200, result)
            except sqlite3.Error:
                return self.json(503, {"ok": False, "error": "world_read_unavailable"})
            except ValueError as exc:
                return self.json(400, {"ok": False, "error": "invalid_world_query", "detail": str(exc)})
        if parsed.path == "/api/update/status":
            return self.json(200, _update_status_payload())
        if route.startswith("/api/update/download/"):
            platform = route.rsplit("/", 1)[-1]
            if platform not in CLIENT_TYPES:
                return self.json(404, {"ok": False, "error": "unsupported_platform"})
            return self._send_client_download(platform)
        if parsed.path == "/fixtures/msc-ingest-control-center-v1.json":
            return self._send_file(INGEST_FIXTURE, "application/json; charset=utf-8")
        if parsed.path.startswith("/api/ingest"):
            return self._proxy("GET", INGEST_UPSTREAM, label="ingest", allow_body=True)
        if parsed.path.startswith("/api/sandbox"):
            return self._proxy("GET", SANDBOX_UPSTREAM, label="sandbox", allow_body=False)
        return super().do_GET()

    def do_POST(self) -> None:
        if self._boot_write_held():
            return
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/")
        if parsed.path.startswith("/api/fabric/"):
            return self._fabric_post(route)
        if parsed.path.startswith("/api/brain/") or parsed.path.startswith("/api/logic/"):
            return self._brain_post(route)
        if parsed.path.startswith("/api/memory/"):
            return self._memory_post(route)
        if parsed.path.startswith("/api/world/"):
            return self._world_post(route)
        if parsed.path.startswith("/api/ingest"):
            return self._proxy("POST", INGEST_UPSTREAM, label="ingest", allow_body=True)
        if parsed.path.startswith("/api/sandbox"):
            return self._proxy("POST", SANDBOX_UPSTREAM, label="sandbox", allow_body=False)
        return super().do_POST()


if __name__ == "__main__":
    host = startup_value("MASTER_HOST", lambda: os.environ.get("MASTER_HOST", "0.0.0.0"))
    port = startup_value("MASTER_PORT", lambda: int(os.environ.get("MASTER_PORT", "8000")))
    print(f"Master System: http://{host}:{port}/master")
    print(f"Dashboard UI: http://{host}:{port}/master/dashboard")
    print(f"Brain Center: http://{host}:{port}/master/brain")
    print(f"Memory Fabric: http://{host}:{port}/master/memory")
    print(f"World Model: http://{host}:{port}/master/world")
    print(f"Cognitive Fabrics: http://{host}:{port}/master/fabrics")
    print(f"Node Inspector: http://{host}:{port}/master/node?node=master")
    print(f"Control UI: http://{host}:{port}/master/control")
    print(f"Ingest UI: http://{host}:{port}/master/ingest -> {INGEST_UPSTREAM}")
    print(f"People UI: http://{host}:{port}/master/people")
    print(f"Handoff Lab: http://{host}:{port}/master/handoff-lab -> {SANDBOX_UPSTREAM}")
    print(f"Update Center: http://{host}:{port}/master/updates")
    serve_master(host, port, H, server_factory=ThreadingHTTPServer, state_dir=master.STATE_DIR)
