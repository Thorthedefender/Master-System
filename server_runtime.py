#!/usr/bin/env python3
"""Canonical portable MSC runtime.

This is the host-neutral entrypoint used by Docker deployments.  It layers a
stable /msc application entrypoint and deployment/remote-access status on top
of the current cognitive integrated runtime.  Hardware-specific concerns stay
outside the cognitive services so the same image can move from a workstation
to Unraid and later to dedicated rack hardware without changing application
routes or state formats.

Remote access metadata is configuration/status only.  This process never holds
Tailscale auth keys, never opens router ports, and never exposes the parked node
connector.
"""
from __future__ import annotations

import os
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import server_attention_integrated as cognitive


REMOTE_PAGE = cognitive.integrated.master.WEB / "routes" / "master" / "remote" / "index.html"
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
    configured = mode != "disabled"
    # The remote edge is intentionally private-only in this architecture.  The
    # application reports any contradictory env request rather than honoring it.
    public_requested = _bool_env("MSC_REMOTE_PUBLIC", False)
    return {
        "ok": True,
        "schema": "MSC-REMOTE-ACCESS-1.0",
        "deployment_host": deployment_host,
        "stable_entrypoint": "/msc",
        "lan_url": lan_url or None,
        "remote": {
            "mode": mode,
            "configured": configured,
            "hostname": hostname or None,
            "url": remote_url or None,
            "private_overlay_required": mode in {"tailscale", "tailnet"},
            "public_exposure": False,
            "public_exposure_requested_but_blocked": public_requested,
        },
        "portability": {
            "container_runtime": True,
            "host_identity_required_by_clients": False,
            "persistent_state_externalized": True,
        },
        "safety": {
            "router_port_forward_required": False,
            "tailscale_auth_key_exposed_to_master": False,
            "docker_socket_exposed_to_master": False,
            "connector_exposed": False,
        },
    }


class H(cognitive.H):
    server_version = "MasterSystem/portable-runtime"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        route = parsed.path.rstrip("/") or "/"
        if route in {"/msc", "/master/dashboard"}:
            return self._send_augmented_page(cognitive.integrated.DASHBOARD_PAGE, DASHBOARD_SCRIPTS)
        if route == "/master/remote":
            return self._send_file(REMOTE_PAGE, "text/html; charset=utf-8")
        if parsed.path == "/api/remote/status":
            return self.json(200, remote_status())
        return super().do_GET()


if __name__ == "__main__":
    host = os.environ.get("MASTER_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTER_PORT", "8000"))
    print(f"MSC portable runtime: http://{host}:{port}/msc")
    print(f"Dashboard: http://{host}:{port}/master/dashboard")
    print(f"Remote access status: http://{host}:{port}/master/remote")
    ThreadingHTTPServer((host, port), H).serve_forever()
