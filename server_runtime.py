#!/usr/bin/env python3
"""Canonical portable MSC runtime.

This host-neutral entrypoint layers stable application routes and deployment
status on top of the current cognitive integrated runtime. The Secure Connector
is a separate edge service; Master talks to its internal admin API with a
host-local token but never opens the Connector database directly.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import server_attention_integrated as cognitive


REMOTE_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "remote" / "index.html"
CONNECTOR_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "connector" / "index.html"
NOTIFICATIONS_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "notifications" / "index.html"
DASHBOARD_SCRIPTS = [
    "/assets/dashboard-attention.js",
    "/assets/dashboard-decision.js",
    "/assets/dashboard-homeostasis.js",
    "/assets/dashboard-skills.js",
    "/assets/dashboard-remote.js",
]


def _bool_env(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def remote_status() -> dict:
    mode = os.environ.get("MSC_REMOTE_ACCESS_MODE", "disabled").strip().lower() or "disabled"
    remote_url = os.environ.get("MSC_REMOTE_ACCESS_URL", "").strip()
    lan_url = os.environ.get("MSC_LAN_URL", "").strip()
    hostname = os.environ.get("MSC_REMOTE_HOSTNAME", "").strip()
    deployment_host = os.environ.get("MSC_DEPLOYMENT_HOST", "portable-docker").strip() or "portable-docker"
    public_enabled = _bool_env("MSC_REMOTE_PUBLIC", False) and mode in {"secure-connector", "connector", "direct-https"}
    private_overlay = mode in {"tailscale", "tailnet"}
    connector_configured = bool(os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "").strip())
    return {
        "ok": True,
        "schema": "MSC-REMOTE-ACCESS-2.0",
        "deployment_host": deployment_host,
        "stable_entrypoint": "/msc",
        "lan_url": lan_url or None,
        "remote": {
            "mode": mode,
            "configured": mode != "disabled",
            "hostname": hostname or None,
            "url": remote_url or None,
            "private_overlay_required": private_overlay,
            "public_exposure": public_enabled,
            "public_component": "secure-connector-edge" if public_enabled else None,
            "device_bound_authentication": mode in {"secure-connector", "connector", "direct-https"},
        },
        "portability": {
            "container_runtime": True,
            "host_identity_required_by_clients": False,
            "persistent_state_externalized": True,
        },
        "safety": {
            "router_port_forward_required": public_enabled,
            "master_publicly_exposed": False,
            "connector_configured": connector_configured,
            "device_private_keys_stored_by_master": False,
            "docker_socket_exposed_to_master": False,
            "connector_database_opened_by_master": False,
        },
    }


def connector_admin_request(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    base = os.environ.get("MSC_CONNECTOR_INTERNAL_URL", "").strip().rstrip("/")
    token = os.environ.get("MSC_CONNECTOR_INTERNAL_TOKEN", "")
    if not base or not token:
        return 503, {"ok": False, "error": "connector_admin_not_configured"}
    url = base + path
    raw = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=raw,
        method=method,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-MSC-Internal-Token": token,
            "User-Agent": "MSC-Master/connector-admin",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
            return int(response.status), payload
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": "connector_admin_http_error", "status": exc.code}
        return int(exc.code), payload
    except Exception as exc:
        return 502, {"ok": False, "error": "connector_admin_unavailable", "detail": str(exc)}


class H(cognitive.H):
    server_version = "MasterSystem/portable-runtime"

    def _connector_admin_allowed(self) -> bool:
        if not _bool_env("MSC_REQUIRE_CONNECTOR_ADMIN_ROLE", False):
            return True
        return self.headers.get("X-MSC-Device-Role", "").strip() == "owner_admin"

    def _connector_admin_denied(self) -> None:
        self.json(403, {"ok": False, "error": "owner_admin_device_required"})

    def _connector_admin_post(self, route: str) -> None:
        if not self._connector_admin_allowed():
            return self._connector_admin_denied()
        try:
            body = self._body_json()
        except Exception as exc:
            return self.json(400, {"ok": False, "error": "invalid_connector_admin_request", "detail": str(exc)})
        if route == "/api/connector-admin/enrollments":
            status, payload = connector_admin_request("POST", "/internal/enrollments", body)
            return self.json(status, payload)
        if route == "/api/connector-admin/notifications":
            status, payload = connector_admin_request("POST", "/internal/notifications", body)
            return self.json(status, payload)
        prefix = "/api/connector-admin/devices/"
        if route.startswith(prefix):
            tail = route[len(prefix):]
            device_id, sep, action = tail.partition("/")
            if not sep or action not in {"approve", "revoke"} or not device_id:
                return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})
            safe_id = urllib.parse.quote(device_id, safe="")
            status, payload = connector_admin_request("POST", f"/internal/devices/{safe_id}/{action}", body)
            return self.json(status, payload)
        return self.json(404, {"ok": False, "error": "connector_admin_route_not_found"})

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route in {"/msc", "/master/dashboard"}:
            return self._send_augmented_page(cognitive.integrated.DASHBOARD_PAGE, DASHBOARD_SCRIPTS)
        if route == "/master/remote":
            return self._send_file(REMOTE_PAGE, "text/html; charset=utf-8")
        if route == "/master/notifications":
            return self._send_file(NOTIFICATIONS_PAGE, "text/html; charset=utf-8")
        if route == "/master/connector":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            return self._send_file(CONNECTOR_PAGE, "text/html; charset=utf-8")
        if parsed.path == "/api/remote/status":
            return self.json(200, remote_status())
        if parsed.path == "/api/connector-admin/state":
            if not self._connector_admin_allowed():
                return self._connector_admin_denied()
            status, payload = connector_admin_request("GET", "/internal/status")
            return self.json(status, payload)
        return super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route.startswith("/api/connector-admin/"):
            return self._connector_admin_post(route)
        return super().do_POST()


if __name__ == "__main__":
    host = os.environ.get("MASTER_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTER_PORT", "8000"))
    print(f"MSC portable runtime: http://{host}:{port}/msc")
    print(f"Dashboard: http://{host}:{port}/master/dashboard")
    print(f"Remote access: http://{host}:{port}/master/remote")
    print(f"Secure Connector admin: http://{host}:{port}/master/connector")
    print(f"Notifications: http://{host}:{port}/master/notifications")
    ThreadingHTTPServer((host, port), H).serve_forever()
