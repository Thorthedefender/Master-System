#!/usr/bin/env python3
"""Master System runtime with cross-system Control Center wiring.

The existing Master runtime remains authoritative for its own state. This layer
adds dedicated UI surfaces and explicit HTTP service proxies:

- /master/dashboard serves the live operational dashboard.
- /master/node serves reusable per-node live inspectors.
- /master/control serves a basic Master + ingest system control page.
- /master/ingest serves the ingest review/delivery Control Center.
- /master/people serves staged person-routing metadata.
- /master/handoff-lab serves the non-authoritative receipt sandbox view.
- /master/updates serves the runtime/client Update Center.
- /api/update/status reports host updater state and staged native-client builds.
- /api/update/download/{desktop|android} serves a specifically staged build.
- /api/ingest/* proxies to the internal ingest node.
- /api/sandbox/* proxies to the isolated receipt sandbox.
- /fixtures/msc-ingest-control-center-v1.json supports offline UI development.

The proxies never open service databases or downstream volumes. Cross-service
communication stays on HTTP boundaries. Runtime deployment remains host-side;
client binaries exposed here are read-only files pre-staged and hash-verified by
the Windows update staging script.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import server as master


ROOT = Path(__file__).resolve().parent
INGEST_UPSTREAM = os.environ.get("MASTER_INGEST_URL", "http://msc-ingest-node:8085").rstrip("/")
SANDBOX_UPSTREAM = os.environ.get("MASTER_SANDBOX_URL", "http://msc-receipt-sandbox:8090").rstrip("/")
DASHBOARD_PAGE = master.WEB / "routes" / "master" / "dashboard" / "index.html"
NODE_PAGE = master.WEB / "routes" / "master" / "node" / "index.html"
CONTROL_PAGE = master.WEB / "routes" / "master" / "control" / "index.html"
INGEST_PAGE = master.WEB / "routes" / "master" / "ingest" / "index.html"
PEOPLE_PAGE = master.WEB / "routes" / "master" / "people" / "index.html"
HANDOFF_LAB_PAGE = master.WEB / "routes" / "master" / "handoff-lab" / "index.html"
UPDATES_PAGE = master.WEB / "routes" / "master" / "updates" / "index.html"
INGEST_FIXTURE = master.WEB / "fixtures" / "msc-ingest-control-center-v1.json"
UPDATE_MANIFEST = Path(os.environ.get("MASTER_UPDATE_MANIFEST", str(ROOT / "config" / "msc-update-manifest.json")))
UPDATE_STATE_DIR = Path(os.environ.get("MASTER_UPDATE_STATE_DIR", "/update-state"))
UPDATE_CACHE_DIR = Path(os.environ.get("MASTER_UPDATE_CACHE_DIR", "/update-cache"))
PROXY_MAX_BODY = int(os.environ.get("MASTER_INGEST_PROXY_MAX_BODY", str(64 * 1024 * 1024)))
PROXY_TIMEOUT = float(os.environ.get("MASTER_INGEST_PROXY_TIMEOUT_SECONDS", "12"))
CLIENT_TYPES = {
    "desktop": ("application/vnd.microsoft.portable-executable", ".exe"),
    "android": ("application/vnd.android.package-archive", ".apk"),
}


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
        "manifest": manifest,
        "clients": clients,
        "runtime": {
            "deployed_sha": (deployment or {}).get("deployed_sha"),
            "approved_sha": (checker or {}).get("approved_sha"),
            "local_sha": (checker or {}).get("local_sha") or (deployment or {}).get("deployed_sha"),
            "last_check": (checker or {}).get("checked_at_utc"),
            "last_deploy": (deployment or {}).get("deployed_at_utc"),
            "health_url": (deployment or {}).get("health_url"),
        },
        "safety": {
            "approval_ref": "deploy-approved",
            "health_gated": True,
            "rollback": True,
            "host_exec_exposed": False,
            "client_cache_read_only": True,
            "client_hash_required": True,
            "connector_mutation": False,
        },
    }


class H(master.H):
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

    def _proxy(self, method: str, upstream: str, *, label: str, allow_body: bool) -> None:
        body = None
        if method == "POST":
            if not allow_body:
                return self.json(405, {"ok": False, "error": "method_not_allowed"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.json(400, {"ok": False, "error": "invalid Content-Length"})
            if length > PROXY_MAX_BODY:
                return self.json(413, {"ok": False, "error": "payload too large"})
            body = self.rfile.read(length) if length else b"{}"

        target = upstream + self.path
        headers = {"Accept": "application/json"}
        if method == "POST":
            headers["Content-Type"] = self.headers.get("Content-Type", "application/json")
        request = Request(target, data=body, method=method, headers=headers)

        try:
            with urlopen(request, timeout=PROXY_TIMEOUT) as response:
                self._relay(response.status, response.headers.get("Content-Type"), response.read())
        except HTTPError as exc:
            self._relay(exc.code, exc.headers.get("Content-Type"), exc.read())
        except (URLError, TimeoutError, OSError) as exc:
            self.json(
                502,
                {
                    "ok": False,
                    "error": f"{label}_upstream_unavailable",
                    "detail": str(exc),
                    "upstream": upstream,
                },
            )

    def _relay(self, status: int, content_type: str | None, raw: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type or "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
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
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/ingest"):
            return self._proxy("POST", INGEST_UPSTREAM, label="ingest", allow_body=True)
        if parsed.path.startswith("/api/sandbox"):
            return self._proxy("POST", SANDBOX_UPSTREAM, label="sandbox", allow_body=False)
        return super().do_POST()


if __name__ == "__main__":
    host = os.environ.get("MASTER_HOST", "0.0.0.0")
    port = int(os.environ.get("MASTER_PORT", "8000"))
    print(f"Master System: http://{host}:{port}/master")
    print(f"Dashboard UI: http://{host}:{port}/master/dashboard")
    print(f"Node Inspector: http://{host}:{port}/master/node?node=master")
    print(f"Control UI: http://{host}:{port}/master/control")
    print(f"Ingest UI: http://{host}:{port}/master/ingest -> {INGEST_UPSTREAM}")
    print(f"People UI: http://{host}:{port}/master/people")
    print(f"Handoff Lab: http://{host}:{port}/master/handoff-lab -> {SANDBOX_UPSTREAM}")
    print(f"Update Center: http://{host}:{port}/master/updates")
    ThreadingHTTPServer((host, port), H).serve_forever()
