#!/usr/bin/env python3
"""
Master System local runtime.

Safe baseline:
- local-only HTTP server
- read-only project/fixture inspection
- explicit local decision/proposal logging
- no shell execution, deployment, Git push/tag, or automatic remediation
"""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
import json, os, datetime, uuid

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "apps" / "master-system" / "web"
DATA = ROOT / "apps" / "master-system" / "dev-data"
RUNTIME = ROOT / ".master-runtime"
RUNTIME.mkdir(exist_ok=True)
DECISIONS = RUNTIME / "decisions.jsonl"
PROPOSALS = RUNTIME / "proposals.json"

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def load_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default

def append_jsonl(path, item):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(item, separators=(",", ":")) + "\n")

def decisions():
    if not DECISIONS.exists(): return []
    out=[]
    for line in DECISIONS.read_text(encoding="utf-8").splitlines()[-100:]:
        try: out.append(json.loads(line))
        except ValueError: pass
    return list(reversed(out))

def project_snapshot():
    roadmap = load_json(ROOT/"full-roadmap.json", {})
    dnt = load_json(DATA/"do-not-touch-yet.json", {})
    aiq = load_json(DATA/"ai-review-queue.json", {})
    return {
        "system":"Master System",
        "platform":"Market Manager Platform",
        "visibility":"private_owner_developer_only",
        "classification":"MY_EYES_ONLY",
        "current_slice":"v015-p3-s8",
        "current_version":"v0.1.5",
        "runtime":"local",
        "safe_mode":True,
        "roadmap_status":"locked_for_review",
        "next_version":"v0.2.x",
        "next_version_purpose":"read-only localhost route/server boundary and dashboard framework",
        "roadmap_versions": len(roadmap.get("versions", [])) if isinstance(roadmap,dict) else None,
        "do_not_touch_count": len(dnt.get("initial_entries", [])),
        "ai_queue_status": aiq.get("status"),
        "decisions_recorded": len(decisions()),
    }

def api_payload(path, method, body=None):
    snap=project_snapshot()
    if path == "/api/health":
        return 200, {"ok":True,"service":"master-system","runtime":"local","safe_mode":True,"time":now()}
    if path == "/api/master/status":
        return 200, snap
    if path == "/api/master/apps":
        routes=[]
        base=WEB/"routes"/"master"
        for p in sorted(base.rglob("index.html")):
            rel=p.relative_to(base).as_posix()
            route="/master" + ("" if rel=="index.html" else "/" + rel[:-10].rstrip("/"))
            routes.append({"route":route,"file":str(p.relative_to(ROOT)).replace("\\","/")})
        return 200, {"items":routes,"count":len(routes)}
    if path == "/api/master/ai":
        handoff=load_json(DATA/"ai-handoff-boundary.json",{})
        queue=load_json(DATA/"ai-review-queue.json",{})
        return 200, {"mode":"proposal_only","execution_enabled":False,
                     "flow":handoff.get("ai_flow"),"handoffs":handoff.get("handoff_steps",[]),
                     "review_queue":queue.get("status"),"proposals":load_json(PROPOSALS,[])}
    if path == "/api/master/dev":
        return 200, {"current_slice":snap["current_slice"],"current_version":snap["current_version"],
                     "blocked":["runtime server before v0.2 approval","AI execution","deployment/push/tag",
                                "automatic remediation"],"safe_capabilities":["route inspection","fixture inspection",
                                "decision logging","proposal drafting"],"decisions":decisions()}
    if path == "/api/master/decisions":
        return 200, {"items":decisions()}
    if path == "/api/master/proposals" and method=="GET":
        return 200, {"items":load_json(PROPOSALS,[])}
    if path == "/api/master/decisions" and method=="POST":
        if not isinstance(body,dict) or body.get("action") not in {"approve","reject","defer"}:
            return 400, {"ok":False,"error":"action must be approve, reject, or defer"}
        item={"id":str(uuid.uuid4()),"time":now(),"action":body["action"],
              "target":str(body.get("target","")).strip()[:200],
              "note":str(body.get("note","")).strip()[:1000]}
        append_jsonl(DECISIONS,item)
        return 201, {"ok":True,"item":item}
    if path == "/api/master/proposals" and method=="POST":
        title=str(body.get("title","")).strip() if isinstance(body,dict) else ""
        summary=str(body.get("summary","")).strip() if isinstance(body,dict) else ""
        if not title or not summary: return 400, {"ok":False,"error":"title and summary are required"}
        items=load_json(PROPOSALS,[])
        item={"id":str(uuid.uuid4()),"created_at":now(),"title":title[:160],"summary":summary[:2000],
              "status":"draft","execution_enabled":False}
        items.insert(0,item); PROPOSALS.write_text(json.dumps(items,indent=2),encoding="utf-8")
        return 201, {"ok":True,"item":item}
    return 404, {"ok":False,"error":"not found"}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(WEB),**kwargs)
    def log_message(self,fmt,*args):
        print("[master]",fmt%args)
    def send_json(self,status,payload):
        raw=json.dumps(payload,indent=2).encode()
        self.send_response(status); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw))); self.send_header("Cache-Control","no-store")
        self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        u=urlparse(self.path).path
        if u.startswith("/api/"):
            status,payload=api_payload(u,"GET"); return self.send_json(status,payload)
        # canonical routes: map /master/x -> web/routes/master/x/index.html
        if u=="/" or u=="/master" or u.startswith("/master/"):
            rel=u[len("/master"):].strip("/")
            target=WEB/"routes"/"master"/rel/"index.html" if rel else WEB/"routes"/"master"/"index.html"
            if target.exists(): return self.serve_path(target)
            return self.send_json(404,{"ok":False,"error":"route not found","route":u})
        return super().do_GET()
    def do_POST(self):
        u=urlparse(self.path).path
        if not u.startswith("/api/"): return self.send_json(405,{"ok":False,"error":"POST only allowed on API routes"})
        try:
            length=int(self.headers.get("Content-Length","0")); body=json.loads(self.rfile.read(length) or b"{}")
        except Exception: return self.send_json(400,{"ok":False,"error":"invalid JSON"})
        status,payload=api_payload(u,"POST",body); self.send_json(status,payload)
    def serve_path(self,target):
        data=target.read_bytes()
        self.send_response(200); self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)

if __name__=="__main__":
    host=os.environ.get("MASTER_HOST","127.0.0.1")
    port=int(os.environ.get("MASTER_PORT","8000"))
    print(f"Master System listening at http://{host}:{port}/master")
    print("Safe mode: local-only; no shell execution or deployment controls.")
    ThreadingHTTPServer((host,port),Handler).serve_forever()
