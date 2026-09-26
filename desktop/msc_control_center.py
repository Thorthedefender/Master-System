from __future__ import annotations

import argparse
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import platform
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

import webview
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from winotify import Notification

APP_NAME = "MSC Control Center"
APP_VERSION = "1.4.1"
DEFAULT_URL = "http://127.0.0.1:8010/msc"
IDENTITY_SCHEMA = "MSC-DESKTOP-DEVICE-1.0"
NOTIFICATION_POLL_SECONDS = 60
MAX_DELIVERED_NOTIFICATIONS = 250


def app_root() -> Path:
    root = Path(os.getenv("APPDATA") or Path.home()) / "MSC"
    root.mkdir(parents=True, exist_ok=True)
    return root


def config_path() -> Path:
    return app_root() / "control-center.json"


def identity_path() -> Path:
    return app_root() / "device-identity.json"


def notification_state_path() -> Path:
    return app_root() / "notification-state.json"


def normalize_url(value: str) -> str:
    text = (value or "").strip()
    if not text:
        return DEFAULT_URL
    if not text.startswith(("http://", "https://")):
        text = "http://" + text
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Enter a valid HTTP or HTTPS MSC address.")
    while text.endswith("/"):
        text = text[:-1]
    return text


def absolute_server_url(server_url: str, path: str) -> str:
    parsed = urllib.parse.urlparse(normalize_url(server_url))
    return urllib.parse.urlunparse((parsed.scheme, parsed.netloc, path, "", "", ""))


def update_status_url(server_url: str) -> str:
    return absolute_server_url(server_url, "/api/update/status")


def notification_inbox_url(server_url: str, limit: int = 100) -> str:
    return absolute_server_url(server_url, "/api/connector/notifications") + "?" + urllib.parse.urlencode({"limit": max(1, min(200, int(limit)))})


def connector_meta_url(server_url: str) -> str:
    return absolute_server_url(server_url, "/api/connector/meta")


def version_tuple(value: str) -> tuple[int, ...]:
    parts = []
    for token in str(value or "").split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts or [0])


def _b64e(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64d(value: str) -> bytes:
    text = str(value or "")
    text += "=" * ((4 - len(text) % 4) % 4)
    return base64.urlsafe_b64decode(text.encode("ascii"))


def _fingerprint(spki_der: bytes) -> str:
    raw = hashlib.sha256(spki_der).hexdigest().upper()
    return ":".join(raw[i:i + 2] for i in range(0, len(raw), 2))


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(value: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is required for the desktop device key")
    buf = ctypes.create_string_buffer(value)
    incoming = DATA_BLOB(len(value), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    outgoing = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptProtectData(ctypes.byref(incoming), "MSC device identity", None, None, None, 0x1, ctypes.byref(outgoing)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel32.LocalFree(outgoing.pbData)


def _dpapi_unprotect(value: bytes) -> bytes:
    if os.name != "nt":
        raise RuntimeError("Windows DPAPI is required for the desktop device key")
    buf = ctypes.create_string_buffer(value)
    incoming = DATA_BLOB(len(value), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    outgoing = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(ctypes.byref(incoming), None, None, None, None, 0x1, ctypes.byref(outgoing)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel32.LocalFree(outgoing.pbData)


def _write_identity(payload: dict[str, Any]) -> None:
    identity_path().write_text(json.dumps(payload, indent=2), encoding="utf-8")


def device_identity() -> dict[str, Any]:
    path = identity_path()
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        private_der = _dpapi_unprotect(_b64d(payload["protected_private_key"]))
        private_key = serialization.load_der_private_key(private_der, password=None)
        if not isinstance(private_key, ec.EllipticCurvePrivateKey) or not isinstance(private_key.curve, ec.SECP256R1):
            raise RuntimeError("Stored MSC device key is not ECDSA P-256")
        public_der = private_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        fp = _fingerprint(public_der)
        if fp != payload.get("fingerprint_sha256"):
            raise RuntimeError("Stored MSC device fingerprint does not match its protected private key")
        return {**payload, "private_key": private_key, "public_key_spki_b64": _b64e(public_der)}

    private_key = ec.generate_private_key(ec.SECP256R1())
    private_der = private_key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public_der = private_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    payload = {
        "schema": IDENTITY_SCHEMA,
        "algorithm": "ecdsa-p256-sha256",
        "device_class": "desktop",
        "device_name": platform.node() or "MSC Windows Console",
        "fingerprint_sha256": _fingerprint(public_der),
        "protected_private_key": _b64e(_dpapi_protect(private_der)),
        "device_id": None,
        "enrollment_status": "not_enrolled",
    }
    _write_identity(payload)
    return {**payload, "private_key": private_key, "public_key_spki_b64": _b64e(public_der)}


def save_enrollment(device_id: str, status: str = "pending") -> dict[str, Any]:
    identity = device_identity()
    stored = {k: v for k, v in identity.items() if k not in {"private_key", "public_key_spki_b64"}}
    stored["device_id"] = device_id
    stored["enrollment_status"] = status
    _write_identity(stored)
    return device_identity()


def json_request(url: str, *, method: str = "GET", body: dict[str, Any] | None = None,
                 bearer: str | None = None, timeout: float = 5.0) -> tuple[int, dict[str, Any]]:
    raw = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Accept": "application/json", "User-Agent": f"MSC-Control-Center/{APP_VERSION}"}
    if raw is not None:
        headers["Content-Type"] = "application/json"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    request = urllib.request.Request(url, data=raw, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
        except Exception:
            payload = {"ok": False, "error": f"HTTP {exc.code}"}
        return int(exc.code), payload


def enroll_device(server_url: str, enrollment_token: str) -> dict[str, Any]:
    identity = device_identity()
    status, payload = json_request(
        absolute_server_url(server_url, "/api/connector/enroll/request"), method="POST",
        body={
            "enrollment_token": enrollment_token,
            "device_name": identity["device_name"],
            "device_class": "desktop",
            "algorithm": identity["algorithm"],
            "public_key_spki_b64": identity["public_key_spki_b64"],
        },
    )
    if status not in {200, 202}:
        return {"ok": False, "error": payload.get("detail") or payload.get("error") or f"HTTP {status}"}
    device = payload.get("device") or {}
    if not device.get("device_id"):
        return {"ok": False, "error": "Connector enrollment response did not contain a device ID"}
    save_enrollment(str(device["device_id"]), str(device.get("status") or "pending"))
    return {"ok": True, "device": device, "fingerprint_sha256": identity["fingerprint_sha256"], "approval_required": True}


def authenticate_device(server_url: str) -> dict[str, Any]:
    identity = device_identity()
    device_id = identity.get("device_id")
    if not device_id:
        return {"ok": False, "error": "device_not_enrolled"}
    status, challenge = json_request(
        absolute_server_url(server_url, "/api/connector/auth/challenge"), method="POST", body={"device_id": device_id}
    )
    if status != 200:
        return {"ok": False, "error": challenge.get("detail") or challenge.get("error") or f"HTTP {status}"}
    signature = identity["private_key"].sign(challenge["message"].encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    status, verified = json_request(
        absolute_server_url(server_url, "/api/connector/auth/verify"), method="POST",
        body={"challenge_id": challenge["challenge_id"], "signature_b64": _b64e(signature)},
    )
    if status != 200:
        return {"ok": False, "error": verified.get("detail") or verified.get("error") or f"HTTP {status}"}
    code = verified.get("web_bootstrap_code")
    if not code:
        return {"ok": False, "error": "Connector did not issue a web bootstrap code"}
    bootstrap = absolute_server_url(server_url, "/api/connector/session/bootstrap") + "?" + urllib.parse.urlencode({"code": code, "next": "/msc"})
    enrolled = save_enrollment(str(device_id), "active")
    return {"ok": True, "bootstrap_url": bootstrap, "native_session_token": verified.get("native_session_token"),
            "device": verified.get("device"), "fingerprint_sha256": enrolled["fingerprint_sha256"]}


def connector_notifications(server_url: str, bearer: str, limit: int = 100) -> tuple[int, list[dict[str, Any]]]:
    status, payload = json_request(notification_inbox_url(server_url, limit), bearer=bearer, timeout=8.0)
    items = payload.get("items") if isinstance(payload, dict) else None
    return status, list(items) if isinstance(items, list) else []


def load_delivered_notification_ids() -> list[str]:
    try:
        payload = json.loads(notification_state_path().read_text(encoding="utf-8"))
        values = payload.get("delivered_ids") or []
        return [str(value) for value in values if str(value).strip()][-MAX_DELIVERED_NOTIFICATIONS:]
    except Exception:
        return []


def save_delivered_notification_ids(values: list[str]) -> None:
    clean = [str(value) for value in values if str(value).strip()][-MAX_DELIVERED_NOTIFICATIONS:]
    notification_state_path().write_text(
        json.dumps({"schema": "MSC-DESKTOP-NOTIFICATIONS-1.0", "delivered_ids": clean}, indent=2),
        encoding="utf-8",
    )


def show_windows_notification(item: dict[str, Any]) -> None:
    title = str(item.get("title") or "MSC notification")[:240]
    body = str(item.get("body") or "")[:4000]
    severity = str(item.get("severity") or "info").upper()
    Notification(app_id=APP_NAME, title=title, msg=body, duration="short").show()


def client_update_status(server_url: str, timeout: float = 3.0, bearer: str | None = None) -> dict[str, object]:
    server_url = normalize_url(server_url)
    url = update_status_url(server_url)
    status, payload = json_request(url, bearer=bearer, timeout=timeout)
    if status != 200:
        return {"ok": False, "current": APP_VERSION, "available": False, "artifact_ready": False,
                "error": payload.get("error") or f"HTTP {status}", "url": url}
    latest = str(((payload.get("manifest") or {}).get("desktop") or {}).get("version") or APP_VERSION)
    artifact = ((payload.get("clients") or {}).get("desktop") or {})
    artifact_version = str(artifact.get("version") or latest)
    artifact_ready = bool(artifact.get("available")) and version_tuple(artifact_version) > version_tuple(APP_VERSION)
    download_path = str(artifact.get("download_url") or "")
    return {
        "ok": True, "current": APP_VERSION, "latest": latest,
        "available": version_tuple(latest) > version_tuple(APP_VERSION), "artifact_ready": artifact_ready,
        "artifact_version": artifact_version if artifact.get("available") else None,
        "download_url": absolute_server_url(server_url, download_path) if download_path.startswith("/") else None,
        "sha256": artifact.get("sha256") if artifact.get("available") else None,
        "size_bytes": artifact.get("size_bytes") if artifact.get("available") else None,
        "url": url, "update_center": absolute_server_url(server_url, "/master/updates"),
    }


def windows_update_dir() -> Path:
    path = app_root() / "updates"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest().lower()


def download_verified_windows_update(update: dict[str, object], bearer: str) -> Path:
    url = str(update.get("download_url") or "").strip()
    expected_sha = str(update.get("sha256") or "").strip().lower()
    version = str(update.get("artifact_version") or update.get("latest") or "unknown").strip()
    expected_size = int(update.get("size_bytes") or 0)
    if not url.startswith(("http://", "https://")):
        raise RuntimeError("Update metadata did not contain a valid download URL")
    if len(expected_sha) != 64 or any(ch not in "0123456789abcdef" for ch in expected_sha):
        raise RuntimeError("Update metadata did not contain a valid SHA-256")
    if not bearer:
        raise RuntimeError("Authenticated Connector session required for update download")

    safe_version = "".join(ch for ch in version if ch.isalnum() or ch in ".-_") or "update"
    target = windows_update_dir() / f"MSC-Control-Center-{safe_version}.exe"
    temporary = target.with_suffix(".exe.download")
    temporary.unlink(missing_ok=True)

    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/vnd.microsoft.portable-executable,application/octet-stream",
            "Authorization": f"Bearer {bearer}",
            "User-Agent": f"MSC-Control-Center/{APP_VERSION}",
        },
    )
    digest = hashlib.sha256()
    received = 0
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                digest.update(chunk)
                received += len(chunk)
        actual_sha = digest.hexdigest().lower()
        if expected_size > 0 and received != expected_size:
            raise RuntimeError(f"Update size mismatch: expected {expected_size}, received {received}")
        if actual_sha != expected_sha:
            raise RuntimeError("Downloaded Windows update failed SHA-256 verification")
        temporary.replace(target)
        return target
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _windows_update_helper_script() -> Path:
    path = windows_update_dir() / "apply-update.ps1"
    path.write_text(r'''param(
  [Parameter(Mandatory=$true)][int]$ParentPid,
  [Parameter(Mandatory=$true)][string]$Target,
  [Parameter(Mandatory=$true)][string]$Staged,
  [Parameter(Mandatory=$true)][string]$ExpectedSha,
  [Parameter(Mandatory=$true)][string]$Backup,
  [Parameter(Mandatory=$true)][string]$LogPath
)
$ErrorActionPreference = "Stop"
function Log([string]$Message) {
  $stamp = (Get-Date).ToUniversalTime().ToString("o")
  Add-Content -LiteralPath $LogPath -Value "$stamp $Message"
}
try {
  Log "waiting for MSC Control Center PID $ParentPid"
  Wait-Process -Id $ParentPid -ErrorAction SilentlyContinue
  Start-Sleep -Milliseconds 500

  $stagedHash = (Get-FileHash -LiteralPath $Staged -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($stagedHash -ne $ExpectedSha.ToLowerInvariant()) {
    throw "staged update hash mismatch"
  }

  if (Test-Path -LiteralPath $Backup) {
    Remove-Item -LiteralPath $Backup -Force
  }
  if (Test-Path -LiteralPath $Target) {
    Copy-Item -LiteralPath $Target -Destination $Backup -Force
  }

  Copy-Item -LiteralPath $Staged -Destination $Target -Force
  $installedHash = (Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($installedHash -ne $ExpectedSha.ToLowerInvariant()) {
    throw "installed update hash mismatch"
  }

  Log "verified replacement installed; restarting MSC Control Center"
  Start-Process -FilePath $Target
  Remove-Item -LiteralPath $Staged -Force -ErrorAction SilentlyContinue
  exit 0
}
catch {
  Log ("update failed: " + $_.Exception.Message)
  try {
    if (Test-Path -LiteralPath $Backup) {
      Copy-Item -LiteralPath $Backup -Destination $Target -Force
      Log "previous executable restored"
      Start-Process -FilePath $Target
    }
  } catch {
    Log ("rollback failed: " + $_.Exception.Message)
  }
  exit 1
}
''', encoding="utf-8")
    return path


def stage_windows_self_update(update: dict[str, object], bearer: str) -> dict[str, object]:
    if os.name != "nt":
        return {"ok": False, "error": "Windows self-update is only available on Windows"}
    if not getattr(sys, "frozen", False):
        return {"ok": False, "error": "Self-update is only available from the packaged MSC Control Center EXE"}

    expected_sha = str(update.get("sha256") or "").strip().lower()
    staged = download_verified_windows_update(update, bearer)
    if _sha256_file(staged) != expected_sha:
        staged.unlink(missing_ok=True)
        return {"ok": False, "error": "Staged update failed final SHA-256 verification"}

    target = Path(sys.executable).resolve()
    backup = target.with_suffix(target.suffix + ".previous")
    helper = _windows_update_helper_script()
    log_path = windows_update_dir() / "update.log"
    args = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy", "Bypass",
        "-WindowStyle", "Hidden",
        "-File", str(helper),
        "-ParentPid", str(os.getpid()),
        "-Target", str(target),
        "-Staged", str(staged),
        "-ExpectedSha", expected_sha,
        "-Backup", str(backup),
        "-LogPath", str(log_path),
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(args, close_fds=True, creationflags=creationflags)
    return {
        "ok": True,
        "version": update.get("artifact_version") or update.get("latest"),
        "staged": str(staged),
        "target": str(target),
        "backup": str(backup),
        "log": str(log_path),
        "restart_required": True,
    }


def load_saved_url() -> str:
    try:
        payload = json.loads(config_path().read_text(encoding="utf-8"))
        return normalize_url(str(payload.get("server_url") or DEFAULT_URL))
    except Exception:
        return DEFAULT_URL


def save_url(url: str) -> None:
    config_path().write_text(json.dumps({"server_url": url, "app_version": APP_VERSION}, indent=2), encoding="utf-8")


def connector_meta(server_url: str, timeout: float = 2.0) -> tuple[bool, dict[str, Any]]:
    try:
        status, payload = json_request(connector_meta_url(server_url), timeout=timeout)
    except Exception:
        return False, {}
    is_connector = (
        status == 200
        and payload.get("schema") == "MSC-SECURE-CONNECTOR-1.0"
        and payload.get("device_authentication") == "required"
    )
    return is_connector, payload if isinstance(payload, dict) else {}



SETUP_HTML = r"""
<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MSC Control Center</title>
<style>:root{color-scheme:dark;font-family:Inter,Segoe UI,system-ui,sans-serif;background:#08111c;color:#eef6ff}*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:radial-gradient(circle at 30% 20%,#16304b 0,#08111c 45%,#050a11 100%)}main{width:min(820px,calc(100vw - 36px));border:1px solid #29425b;border-radius:22px;background:#0b1725ee;box-shadow:0 30px 80px #0009;padding:30px}.eyebrow{font-size:.73rem;letter-spacing:.16em;text-transform:uppercase;color:#6dd6ff}.status{display:inline-flex;border:1px solid #5b4920;border-radius:999px;padding:5px 10px;color:#ffd36c;background:#201a0d;margin-bottom:18px}h1{font-size:clamp(2rem,5vw,3.8rem);letter-spacing:-.055em;margin:.1em 0 .25em}p{color:#9eb2c7;line-height:1.6}label{display:block;color:#9eb2c7;font-size:.82rem;margin:18px 0 7px}.row{display:flex;gap:8px}input{flex:1;min-width:0;border:1px solid #29425b;border-radius:12px;background:#07101a;color:#fff;padding:13px 14px;font:inherit;outline:none}input:focus{border-color:#4bb9ee}button{border:1px solid #35516b;border-radius:12px;padding:12px 16px;background:#112337;color:#eef6ff;font:inherit;font-weight:650;cursor:pointer}button.primary{background:#1d7eb0;border-color:#54c8ff}button:hover{filter:brightness(1.08)}#message{min-height:1.6em;margin-top:13px;color:#9eb2c7}.bad{color:#ff8696!important}.good{color:#75e3a8!important}.foot{margin-top:25px;padding-top:18px;border-top:1px solid #20364b;font-size:.8rem;color:#71889f}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}.identity{margin-top:18px;border:1px solid #29425b;border-radius:12px;padding:12px;background:#07101a}.identity b,.identity span{display:block}.identity span{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;color:#72d8ff;font-size:.76rem;word-break:break-all;margin-top:4px}@media(max-width:560px){main{padding:22px}.row{display:grid}button{width:100%}}</style></head>
<body><main><div class="status">MSC device trust</div><div class="eyebrow">Windows Owner Console · v1.4.1</div><h1>MSC Control Center</h1><p>This desktop owns a device-bound ECDSA P-256 identity protected by Windows DPAPI. MSC access requires the Secure Connector. This app signs a one-time challenge with the enrolled device key before the web control surface is opened.</p><div class="identity"><b>This device fingerprint</b><span>__FINGERPRINT__</span><small id="device-id">__DEVICE_ID__</small></div><label for="server">MSC server</label><div class="row"><input id="server" value="__SERVER__" autocomplete="off" spellcheck="false"><button class="primary" onclick="connect()">Connect</button></div><label for="token">One-time enrollment token</label><div class="row"><input id="token" placeholder="Only needed when enrolling this device"><button onclick="enroll()">Enroll device</button></div><div class="actions"><button onclick="useLocal()">Use local MSC</button><button onclick="openBrowser()">Open address in browser</button><button onclick="openAlerts()">Open alerts</button><button onclick="checkUpdate()">Check app update</button></div><div id="message">Waiting for MSC…</div><div class="foot">The private key never leaves this Windows profile. MSC stores the public key and its SHA-256 fingerprint. Native notification checks and updates go through MSC rather than embedding GitHub or cloud-push credentials.</div></main>
<script>const box=document.getElementById('server'),token=document.getElementById('token'),msg=document.getElementById('message');async function connect(){msg.className='';msg.textContent='Authenticating device and checking MSC…';const r=await pywebview.api.connect(box.value);if(!r.ok){msg.className='bad';msg.textContent='Connection failed · '+r.error;}}async function enroll(){if(!token.value.trim()){msg.className='bad';msg.textContent='Paste a one-time enrollment token first.';return;}msg.className='';msg.textContent='Sending public key enrollment request…';const r=await pywebview.api.enroll(box.value,token.value.trim());if(!r.ok){msg.className='bad';msg.textContent='Enrollment failed · '+r.error;return;}token.value='';msg.className='good';msg.textContent='Enrollment requested. Approve this fingerprint in the Connector owner console, then press Connect.';}function useLocal(){box.value='http://127.0.0.1:8010/msc';connect();}async function openBrowser(){const r=await pywebview.api.open_browser(box.value);if(!r.ok){msg.className='bad';msg.textContent=r.error;}}async function openAlerts(){await pywebview.api.open_notifications(box.value);}async function checkUpdate(){msg.className='';msg.textContent='Checking MSC Update Center…';const r=await pywebview.api.check_update(box.value);if(!r.ok){msg.className='bad';msg.textContent='Update check failed · '+r.error;return;}msg.className=r.available?'good':'';msg.textContent=r.available?(r.artifact_ready?`Desktop update ready · ${r.current} → ${r.artifact_version}`:`Desktop update listed · ${r.current} → ${r.latest}`):`Desktop is current · ${r.current}`;if(r.artifact_ready&&confirm(`Install verified MSC Control Center ${r.artifact_version} now? The app will close and restart automatically.`)){msg.className='';msg.textContent='Downloading and verifying update…';const install=await pywebview.api.install_update(box.value);if(!install.ok){msg.className='bad';msg.textContent='Update failed · '+install.error;}else{msg.className='good';msg.textContent='Verified update staged · restarting…';}}}box.addEventListener('keydown',e=>{if(e.key==='Enter')connect();});</script></body></html>
"""


class Bridge:
    def __init__(self, window: webview.Window):
        self.window = window
        self.native_session_token: str | None = None
        self.notification_server: str | None = None
        self.notification_thread: threading.Thread | None = None
        self.notification_stop = threading.Event()
        self.update_prompt_started = False

    def _refresh_native_session(self) -> bool:
        if not self.notification_server:
            return False
        result = authenticate_device(self.notification_server)
        if not result.get("ok"):
            return False
        self.native_session_token = str(result.get("native_session_token") or "") or None
        return bool(self.native_session_token)

    def _poll_notifications_once(self) -> None:
        if not self.notification_server or not self.native_session_token:
            return
        status, items = connector_notifications(self.notification_server, self.native_session_token, 100)
        if status == 401 and self._refresh_native_session():
            status, items = connector_notifications(self.notification_server, self.native_session_token or "", 100)
        if status != 200:
            return
        delivered_order = load_delivered_notification_ids()
        delivered = set(delivered_order)
        changed = False
        for item in reversed(items):
            if item.get("acknowledged_at") is not None:
                continue
            notification_id = str(item.get("notification_id") or "")
            if not notification_id or notification_id in delivered:
                continue
            try:
                show_windows_notification(item)
            except Exception:
                continue
            delivered.add(notification_id)
            delivered_order.append(notification_id)
            changed = True
        if changed:
            save_delivered_notification_ids(delivered_order)

    def _notification_loop(self) -> None:
        while not self.notification_stop.is_set():
            try:
                self._poll_notifications_once()
            except Exception:
                pass
            self.notification_stop.wait(NOTIFICATION_POLL_SECONDS)

    def start_notifications(self, server_url: str) -> None:
        self.notification_server = normalize_url(server_url)
        if self.notification_thread and self.notification_thread.is_alive():
            return
        self.notification_stop.clear()
        self.notification_thread = threading.Thread(target=self._notification_loop, name="msc-desktop-notifications", daemon=True)
        self.notification_thread.start()

    def _close_for_update(self) -> None:
        time.sleep(0.75)
        try:
            self.window.destroy()
        except Exception:
            os._exit(0)

    def install_update(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
            if not self.native_session_token:
                result = authenticate_device(url)
                if not result.get("ok"):
                    return {"ok": False, "error": result.get("error") or "Device authentication failed"}
                self.native_session_token = str(result.get("native_session_token") or "") or None
            update = client_update_status(url, bearer=self.native_session_token)
            if not update.get("ok"):
                return {"ok": False, "error": update.get("error") or "Update status unavailable"}
            if not update.get("artifact_ready"):
                return {"ok": False, "error": "No newer verified Windows artifact is staged on MSC"}
            result = stage_windows_self_update(update, self.native_session_token or "")
            if result.get("ok"):
                threading.Thread(target=self._close_for_update, name="msc-desktop-update-close", daemon=True).start()
            return result
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def _prompt_update_worker(self, server_url: str) -> None:
        time.sleep(4)
        try:
            update = client_update_status(server_url, bearer=self.native_session_token)
            if not update.get("artifact_ready"):
                return
            version = str(update.get("artifact_version") or update.get("latest") or "new")
            answer = ctypes.windll.user32.MessageBoxW(
                None,
                f"MSC Control Center {version} is staged and verified by the Update Center.\n\n"
                "Download it through the authenticated Connector, verify SHA-256 locally, "
                "replace this EXE, and restart now?",
                f"{APP_NAME} update",
                0x00000004 | 0x00000040 | 0x00000100,
            )
            if answer != 6:
                return
            result = stage_windows_self_update(update, self.native_session_token or "")
            if not result.get("ok"):
                ctypes.windll.user32.MessageBoxW(
                    None,
                    str(result.get("error") or "Windows update failed"),
                    f"{APP_NAME} update failed",
                    0x00000010,
                )
                return
            self._close_for_update()
        except Exception as exc:
            try:
                ctypes.windll.user32.MessageBoxW(None, str(exc), f"{APP_NAME} update failed", 0x00000010)
            except Exception:
                pass

    def schedule_update_prompt(self, server_url: str) -> None:
        if os.name != "nt" or not getattr(sys, "frozen", False) or self.update_prompt_started:
            return
        self.update_prompt_started = True
        threading.Thread(
            target=self._prompt_update_worker,
            args=(normalize_url(server_url),),
            name="msc-desktop-update-prompt",
            daemon=True,
        ).start()

    def connect(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        save_url(url)
        is_connector, _ = connector_meta(url)
        if is_connector:
            result = authenticate_device(url)
            if not result.get("ok"):
                return result
            self.native_session_token = str(result.get("native_session_token") or "") or None
            self.start_notifications(url)
            self.schedule_update_prompt(url)
            self.window.load_url(str(result["bootstrap_url"]))
            return {"ok": True, "url": url, "mode": "secure-connector", "device": result.get("device")}

        return {
            "ok": False,
            "error": (
                "Connection refused: target did not identify as the MSC Secure Connector. "
                "Use the LAN Connector URL or your HTTPS MSC hostname."
            ),
        }

    def enroll(self, value: str, token: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
            save_url(url)
            return enroll_device(url, token)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_browser(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value); webbrowser.open(url); return {"ok": True, "url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_notifications(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
            self.window.load_url(absolute_server_url(url, "/master/notifications"))
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def check_update(self, value: str) -> dict[str, object]:
        try:
            return client_update_status(normalize_url(value), bearer=self.native_session_token)
        except Exception as exc:
            return {"ok": False, "current": APP_VERSION, "available": False, "artifact_ready": False, "error": str(exc)}


def setup_html(url: str) -> str:
    try:
        identity = device_identity()
        fingerprint = identity["fingerprint_sha256"]
        device_id = identity.get("device_id") or "Not enrolled yet"
    except Exception as exc:
        fingerprint = f"Identity error: {exc}"
        device_id = "Unavailable"
    return (SETUP_HTML.replace("__SERVER__", url.replace("&", "&amp;").replace('"', "&quot;"))
            .replace("__FINGERPRINT__", str(fingerprint)).replace("__DEVICE_ID__", str(device_id)))


def main() -> None:
    parser = argparse.ArgumentParser(description="MSC Control Center Windows shell")
    parser.add_argument("--server", help="MSC server URL")
    parser.add_argument("--reset-server", action="store_true", help="Forget the saved server URL")
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.self_test:
        assert normalize_url("127.0.0.1:8010/msc") == DEFAULT_URL
        assert update_status_url(DEFAULT_URL) == "http://127.0.0.1:8010/api/update/status"
        assert notification_inbox_url(DEFAULT_URL, 7) == "http://127.0.0.1:8010/api/connector/notifications?limit=7"
        assert connector_meta_url(DEFAULT_URL) == "http://127.0.0.1:8010/api/connector/meta"
        remote = normalize_url("https://msc.example.invalid/msc")
        assert remote == "https://msc.example.invalid/msc"
        assert connector_meta_url(remote) == "https://msc.example.invalid/api/connector/meta"
        assert update_status_url(remote) == "https://msc.example.invalid/api/update/status"
        assert version_tuple("1.4.0") > version_tuple("1.3.0")
        private = ec.generate_private_key(ec.SECP256R1())
        message = b"MSC desktop identity self-test"
        signature = private.sign(message, ec.ECDSA(hashes.SHA256()))
        private.public_key().verify(signature, message, ec.ECDSA(hashes.SHA256()))
        if os.name == "nt":
            sample = b"msc-dpapi-self-test"
            assert _dpapi_unprotect(_dpapi_protect(sample)) == sample
        return

    if args.reset_server:
        try: config_path().unlink(missing_ok=True)
        except Exception: pass

    url = normalize_url(args.server) if args.server else load_saved_url()
    if args.server: save_url(url)
    try:
        identity = device_identity()
    except Exception:
        identity = {}

    is_connector, _ = connector_meta(url)
    initial_url = None
    initial_html = None
    initial_session_token: str | None = None

    if is_connector and identity.get("device_id"):
        result = authenticate_device(url)
        if result.get("ok"):
            initial_url = str(result["bootstrap_url"])
            initial_session_token = str(result.get("native_session_token") or "") or None
        else:
            initial_html = setup_html(url)
    else:
        # Never auto-open an arbitrary reachable legacy/direct endpoint from a
        # saved config. The setup/trust screen stays in front unless the target
        # is positively identified as the Secure Connector and this device is
        # already enrolled. Direct-mode endpoints remain available through the
        # explicit Connect button.
        initial_html = setup_html(url)

    window = webview.create_window(APP_NAME, url=initial_url, html=initial_html, width=1440, height=920,
                                   min_size=(860, 560), background_color="#08111c")
    bridge = Bridge(window)
    if initial_session_token:
        bridge.native_session_token = initial_session_token
        bridge.start_notifications(url)
        bridge.schedule_update_prompt(url)
    window.expose(
        bridge.connect,
        bridge.enroll,
        bridge.open_browser,
        bridge.open_notifications,
        bridge.check_update,
        bridge.install_update,
    )
    webview.start(debug=False, private_mode=False)
    bridge.notification_stop.set()


if __name__ == "__main__":
    main()
