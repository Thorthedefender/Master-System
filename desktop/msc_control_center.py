from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import webview

APP_NAME = "MSC Control Center"
APP_VERSION = "1.2.0"
DEFAULT_URL = "http://127.0.0.1:8010/msc"


def config_path() -> Path:
    root = Path(os.getenv("APPDATA") or Path.home()) / "MSC"
    root.mkdir(parents=True, exist_ok=True)
    return root / "control-center.json"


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


def version_tuple(value: str) -> tuple[int, ...]:
    parts = []
    for token in str(value or "").split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts or [0])


def client_update_status(server_url: str, timeout: float = 3.0) -> dict[str, object]:
    server_url = normalize_url(server_url)
    url = update_status_url(server_url)
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": f"MSC-Control-Center/{APP_VERSION}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "current": APP_VERSION, "available": False, "artifact_ready": False, "error": str(exc), "url": url}
    latest = str(((payload.get("manifest") or {}).get("desktop") or {}).get("version") or APP_VERSION)
    artifact = ((payload.get("clients") or {}).get("desktop") or {})
    artifact_version = str(artifact.get("version") or latest)
    artifact_ready = bool(artifact.get("available")) and version_tuple(artifact_version) > version_tuple(APP_VERSION)
    download_path = str(artifact.get("download_url") or "")
    return {
        "ok": True,
        "current": APP_VERSION,
        "latest": latest,
        "available": version_tuple(latest) > version_tuple(APP_VERSION),
        "artifact_ready": artifact_ready,
        "artifact_version": artifact_version if artifact.get("available") else None,
        "download_url": absolute_server_url(server_url, download_path) if download_path.startswith("/") else None,
        "sha256": artifact.get("sha256") if artifact.get("available") else None,
        "size_bytes": artifact.get("size_bytes") if artifact.get("available") else None,
        "url": url,
        "update_center": absolute_server_url(server_url, "/master/updates"),
    }


def load_saved_url() -> str:
    try:
        payload = json.loads(config_path().read_text(encoding="utf-8"))
        return normalize_url(str(payload.get("server_url") or DEFAULT_URL))
    except Exception:
        return DEFAULT_URL


def save_url(url: str) -> None:
    config_path().write_text(
        json.dumps({"server_url": url, "app_version": APP_VERSION}, indent=2),
        encoding="utf-8",
    )


def reachable(url: str, timeout: float = 2.0) -> tuple[bool, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": f"MSC-Control-Center/{APP_VERSION}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return 200 <= int(response.status) < 500, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return exc.code < 500, f"HTTP {exc.code}"
    except Exception as exc:
        return False, str(exc)


SETUP_HTML = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>MSC Control Center</title>
<style>
:root{color-scheme:dark;font-family:Inter,Segoe UI,system-ui,sans-serif;background:#08111c;color:#eef6ff}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:radial-gradient(circle at 30% 20%,#16304b 0,#08111c 45%,#050a11 100%)}
main{width:min(760px,calc(100vw - 36px));border:1px solid #29425b;border-radius:22px;background:#0b1725ee;box-shadow:0 30px 80px #0009;padding:30px}
.eyebrow{font-size:.73rem;letter-spacing:.16em;text-transform:uppercase;color:#6dd6ff}.status{display:inline-flex;border:1px solid #5b4920;border-radius:999px;padding:5px 10px;color:#ffd36c;background:#201a0d;margin-bottom:18px}
h1{font-size:clamp(2rem,5vw,3.8rem);letter-spacing:-.055em;margin:.1em 0 .25em}p{color:#9eb2c7;line-height:1.6}label{display:block;color:#9eb2c7;font-size:.82rem;margin:24px 0 7px}
.row{display:flex;gap:8px}input{flex:1;min-width:0;border:1px solid #29425b;border-radius:12px;background:#07101a;color:#fff;padding:13px 14px;font:inherit;outline:none}input:focus{border-color:#4bb9ee}
button{border:1px solid #35516b;border-radius:12px;padding:12px 16px;background:#112337;color:#eef6ff;font:inherit;font-weight:650;cursor:pointer}button.primary{background:#1d7eb0;border-color:#54c8ff}button:hover{filter:brightness(1.08)}
#message{min-height:1.6em;margin-top:13px;color:#9eb2c7}.bad{color:#ff8696!important}.good{color:#75e3a8!important}.foot{margin-top:25px;padding-top:18px;border-top:1px solid #20364b;font-size:.8rem;color:#71889f}.actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}@media(max-width:560px){main{padding:22px}.row{display:grid}button{width:100%}}
</style>
</head>
<body>
<main>
  <div class="status">MSC runtime not reached yet</div>
  <div class="eyebrow">Windows Control Surface · v1.2.0</div>
  <h1>MSC Control Center</h1>
  <p>The desktop shell is ready. Enter the MSC gateway address and connect. Once the gateway is available, this window becomes the live Control Center.</p>
  <label for="server">MSC server</label>
  <div class="row"><input id="server" value="__SERVER__" autocomplete="off" spellcheck="false"><button class="primary" onclick="connect()">Connect</button></div>
  <div class="actions"><button onclick="useLocal()">Use local MSC</button><button onclick="openBrowser()">Open in browser</button><button onclick="checkUpdate()">Check app update</button></div>
  <div id="message">Waiting for MSC…</div>
  <div class="foot">Native update checks go through MSC's Update Center. The desktop client does not contain private GitHub credentials.</div>
</main>
<script>
const box=document.getElementById('server'), msg=document.getElementById('message');
async function connect(){msg.className='';msg.textContent='Checking MSC…';const r=await pywebview.api.connect(box.value);if(!r.ok){msg.className='bad';msg.textContent='Connection failed · '+r.error;}}
function useLocal(){box.value='http://127.0.0.1:8010/msc';connect();}
async function openBrowser(){const r=await pywebview.api.open_browser(box.value);if(!r.ok){msg.className='bad';msg.textContent=r.error;}}
async function checkUpdate(){msg.className='';msg.textContent='Checking MSC Update Center…';const r=await pywebview.api.check_update(box.value);if(!r.ok){msg.className='bad';msg.textContent='Update check failed · '+r.error;return;}msg.className=r.available?'good':'';msg.textContent=r.available?(r.artifact_ready?`Desktop update ready · ${r.current} → ${r.artifact_version}`:`Desktop update listed · ${r.current} → ${r.latest} · binary not staged yet`):`Desktop is current · ${r.current}`;}
box.addEventListener('keydown',e=>{if(e.key==='Enter')connect();});
</script>
</body>
</html>
"""


class Bridge:
    def __init__(self, window: webview.Window):
        self.window = window

    def connect(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        ok, detail = reachable(url)
        if not ok:
            return {"ok": False, "error": detail}
        save_url(url)
        self.window.load_url(url)
        return {"ok": True, "url": url}

    def open_browser(self, value: str) -> dict[str, object]:
        try:
            url = normalize_url(value)
            webbrowser.open(url)
            return {"ok": True, "url": url}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def check_update(self, value: str) -> dict[str, object]:
        try:
            return client_update_status(normalize_url(value))
        except Exception as exc:
            return {"ok": False, "current": APP_VERSION, "available": False, "artifact_ready": False, "error": str(exc)}


def startup_probe(window: webview.Window, url: str) -> None:
    status = client_update_status(url)
    if status.get("ok") and status.get("artifact_ready"):
        window.set_title(f"{APP_NAME} · update {status.get('artifact_version')} ready")
    elif status.get("ok") and status.get("available"):
        window.set_title(f"{APP_NAME} · update {status.get('latest')} listed")
    else:
        window.set_title(f"{APP_NAME} · v{APP_VERSION}")


def main() -> None:
    parser = argparse.ArgumentParser(description="MSC Control Center Windows shell")
    parser.add_argument("--server", help="MSC server URL, e.g. http://127.0.0.1:8010/msc")
    parser.add_argument("--reset-server", action="store_true", help="Forget the saved server URL")
    parser.add_argument("--self-test", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.self_test:
        assert normalize_url("127.0.0.1:8010/msc") == DEFAULT_URL
        assert normalize_url(DEFAULT_URL + "/") == DEFAULT_URL
        assert update_status_url(DEFAULT_URL) == "http://127.0.0.1:8010/api/update/status"
        assert absolute_server_url(DEFAULT_URL, "/api/update/download/desktop") == "http://127.0.0.1:8010/api/update/download/desktop"
        assert version_tuple("1.2.0") > version_tuple("1.1.9")
        config_path().parent.mkdir(parents=True, exist_ok=True)
        return

    if args.reset_server:
        try:
            config_path().unlink(missing_ok=True)
        except Exception:
            pass

    url = normalize_url(args.server) if args.server else load_saved_url()
    if args.server:
        save_url(url)

    ok, _ = reachable(url)
    initial = url if ok else SETUP_HTML.replace("__SERVER__", url.replace("&", "&amp;").replace('"', "&quot;"))

    window = webview.create_window(
        APP_NAME,
        url=initial if ok else None,
        html=None if ok else initial,
        width=1440,
        height=920,
        min_size=(860, 560),
        background_color="#08111c",
    )
    bridge = Bridge(window)
    window.expose(bridge.connect, bridge.open_browser, bridge.check_update)
    webview.start(lambda: startup_probe(window, url), debug=False, private_mode=False)


if __name__ == "__main__":
    main()
